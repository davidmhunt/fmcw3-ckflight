"""The sourcing routes of the 2-RX as report 13 shows them (par-21 step 5).

Reads parts/out/routes.csv and parts/out/purchase_list.csv (written by parts/sourcing_routes.py,
the stock check of the date in the files; env FMCW_ROUTES and FMCW_PURCHASE name others) and gives
the route of a ref, the chips of an item, the counts per route and the buy-now lines. Report 14 has
the full route sections; this module only carries what the items and the answer slide of report 13
need. The 1-RX is shelved (the user, 2026-12-08) and has no route.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "parts")]
import sourcing_routes as sr  # noqa: E402

ROUTES = sr.ROUTES
LABEL = {"jlc-stock": "JLC stock", "global-sourcing": "JLC global sourcing",
         "needs-replacement": "Needs a replacement", "digikey-direct": "DigiKey, hand-solder"}
WORST_FIRST = ("needs-replacement", "global-sourcing", "digikey-direct", "jlc-stock")
SHELVED_CHIP = "Not bought"       # a 1-RX-only item: nothing is bought for it now


def _when(iso: str) -> str:
    """'2026-12-08T20:45+00:00' -> '2026-12-08 20:45 UTC'; '2026-12-14T12:09-05:00' -> '2026-12-14 12:09 -05'."""
    t = dt.datetime.fromisoformat(iso)
    off = t.utcoffset()
    zone = "UTC" if not off else f"{'+' if off >= dt.timedelta(0) else '-'}{abs(off) // dt.timedelta(hours=1):02d}"
    return f"{t:%Y-%m-%d %H:%M} {zone}"


def _read(path: Path) -> list[dict]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


class Routes:
    def __init__(self, routes: Path | None = None, purchase: Path | None = None):
        self.routes_path = Path(routes or os.environ.get("FMCW_ROUTES", ROOT / "parts/out/routes.csv"))
        self.purchase_path = Path(purchase or os.environ.get("FMCW_PURCHASE", ROOT / "parts/out/purchase_list.csv"))
        self.lines = [r for r in _read(self.routes_path) if r["board"] == "2rx"]
        self.purchase = [p for p in _read(self.purchase_path) if p["board"] == "2rx"]
        self.by_ref: dict[str, dict] = {}
        for r in self.lines:
            for ref in r["refs"].split(";"):
                self.by_ref[ref.strip()] = r
        self.db = self.lines[0]["jlc_db_date"] if self.lines else ""
        self.dk = sorted({r["dk_checked"] for r in self.lines if r["dk_checked"]})
        self.boards = self.lines[0]["boards"] if self.lines else ""   # the board count the routes were made for

    def route_of(self, ref: str) -> str | None:
        r = self.by_ref.get(ref)
        return r["route"] if r else None

    def routes_of(self, refs: list[str]) -> list[str]:
        """The distinct routes of `refs` (2-RX), worst first."""
        got = {self.route_of(x) for x in refs} - {None}
        return [k for k in WORST_FIRST if k in got]

    def chips(self, refs: list[str]) -> list[str]:
        """Chip labels of an item's 2-RX refs; 'Not bought' when it names no 2-RX line."""
        rs = self.routes_of(refs)
        return [LABEL[k] for k in rs[:2]] or [SHELVED_CHIP]

    def counts(self) -> dict[str, dict]:
        tot = sr.totals(self.purchase)
        return {k: {"lines": sum(r["route"] == k for r in self.lines), "to_buy": tot[k]["lines"],
                    "units": tot[k]["units"], "usd": tot[k]["price"]} for k in ROUTES}

    def buy_now(self) -> list[dict]:
        return [p for p in self.purchase if p["buy_now"]]

    def stamp(self) -> str:
        # each end in the zone its check recorded ('+00:00' is UTC; the 2026-12-14 checks are -05:00)
        win = (f"{_when(self.dk[0])} to {_when(self.dk[-1])}" if self.dk else "none cached")
        return f"JLC database of {self.db}, DigiKey {win}"

    def short(self, refs: list[str]) -> str:
        """The routes of `refs` in a few words, for a slide caption."""
        rs = self.routes_of(refs)
        return " and ".join(LABEL[k] for k in rs) if rs else "not bought for the 2-RX"

    def line_text(self, refs: list[str]) -> str:
        """One line for the Route row of an item: each route of its 2-RX refs with the stock of the check."""
        lines = list({self.by_ref[x]["refs"]: self.by_ref[x] for x in refs if x in self.by_ref}.values())
        if not lines:
            return "Not bought for the 2-RX."
        if len(lines) > 3:
            return f"{', '.join(LABEL[k] for k in self.routes_of(refs))} ({len(lines)} lines of the 2-RX); {self.stamp()}."
        out = [f"{LABEL[r['route']]}: {r['mpn']} needs {r['need']} + {r['spares']} spares, JLC {r['jlc_stock']}, "
               f"DigiKey {r['dk_stock'] if r['dk_stock'] != '' else ('not listed' if r['dk_checked'] else 'not asked')}"
               for r in lines]
        return "; ".join(out) + f" ({self.stamp()})."


def item_text(rt: Routes, it: dict) -> str:
    """The Route row of a decisions.yaml item: the stock lines of its 2-RX refs and its route_note."""
    refs = [str(r) for r in (it.get("refs") or {}).get("2rx", [])]
    text = rt.line_text(refs)
    return f"{text} {it['route_note']}" if it.get("route_note") else text


def load() -> Routes:
    return Routes()
