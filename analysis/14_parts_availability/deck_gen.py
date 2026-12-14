"""par-14, reworked by par-21 step 5: the slide list (deck.yaml) of the sourcing deck, made from
parts/out/routes.csv, the purchase list, the latest snapshot and actions.yaml.

deck.yaml is written by figures.py (which calls `write`) on every build, so it cannot drift from
the data; do not edit it by hand. `python deck_gen.py` writes it alone.

par-22 step 5: the deck follows docs/design-review-decks.md and is a reference deck (standard:
design-review, reference: true; no slide cap, the user 2026-12-08): one slide per follow-up line.
Order: title; purpose and decisions needed; bottom line (counts per route; the purchase list, buy
now); how a line gets its route; one slide per actions.yaml entry, most important first (decisions,
then real supply risks, then the lines flagged only for a missing second source: avail_data
Item.rank); what changed since the previous check (the FPGA is bought); risks and actions; Backup
(provenance with the check times, one table per route, stock against need, the at-risk lines, the
shelved 1-RX in one slide, how to reproduce). Stock on the main slides carries the day of the check;
the time is only in Backup. The full tables are in the report's appendix and in parts/out/*.csv.
The 1-RX is shelved (2026-12-08): only its Backup slide names it.
The text builders here are used by writeup_gen.py too, so the deck and the PDF say the same.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import avail_data as ad  # noqa: E402

TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"
X = "×"
FRONT = 5          # slides before the first follow-up: title, purpose, bottom line (2), how a line gets its route
MAIN_ROWS = 12     # most rows of a table on a main slide (tests/test_deck_standard.py)
PILL_FILL = {"Decision needed": "blue", "Marginal": "warn", "Information": "neutral", "Meets": "good"}
SHELVED = "The 1-RX is shelved (the user, 2026-12-08) and not checked: it has no route, count or purchase here."
ROUTE_FILL = {"JLC stock": "good", "JLC global sourcing": "orange", "Needs a replacement": "bad",
              "DigiKey, hand-solder": "lilac"}


def factor() -> int:
    return sr().THIN_FACTOR


def sr():
    return ad.sr


# ------------------------------------------------------------------------------ text builders
def money(v: float) -> str:
    return f"{v:,.2f}"


def counts_rows(data: ad.Data) -> list[list[str]]:
    c = data.counts()
    rows = []
    for k in ad.ROUTES:
        x = c[k]
        rows.append([ad.ROUTE_LABEL[k], str(x["lines"]), str(x["to_buy_lines"]), str(x["units"]),
                     money(x["usd"]) + (f" + {x['unpriced']} unpriced" if x["unpriced"] else ""), ad.ROUTE_MEANS[k]])
    rows.append(["All", str(sum(x["lines"] for x in c.values())), str(sum(x["to_buy_lines"] for x in c.values())),
                 str(sum(x["units"] for x in c.values())), money(sum(x["usd"] for x in c.values())),
                 "every fitted line of the 2-RX is in one route"])
    return rows


COUNT_HEAD = ["Route", "Lines", "Lines to buy", "Units to buy", "USD", "What it means"]


def answer_title(data: ad.Data) -> str:
    c = data.counts()
    return (f"In JLC stock {c['jlc-stock']['lines']}, to source {c['global-sourcing']['lines']}, "
            f"to replace {c['needs-replacement']['lines']}")


def buy_now_rows(data: ad.Data) -> list[list[str]]:
    rows = []
    for p in data.buy_now():
        part = p["mpn"] + (f" ({p['lcsc']})" if p["lcsc"] else "")
        dk = p["dk_stock"] if p["dk_stock"] != "" else ("not listed" if p["dk_checked"] else "not asked")
        rows.append([ad.refs_text(p["refs"]), part, f"{p['need']} + {p['spares']}" + (f" - {p['held']} held" if p["held"] else ""),
                     p["buy_qty"], ad.ROUTE_LABEL[p["route"]], f"{p['jlc_db_stock']} / {dk}", p["unit_price"], p["ext_price"],
                     p["at_risk"] or ""])
    return rows


BUY_HEAD = ["Refs", "Part", "Need + spares", "To buy", "Route", "Stock JLC / DigiKey", "Unit USD", "Ext USD", "Risk"]


def jlc_rest(data: ad.Data) -> dict:
    """What the jlc-stock lines without a buy-now mark cost, for the note under the buy-now table."""
    rows = [p for p in data.purchase if p["route"] == "jlc-stock" and not p["buy_now"]]
    return {"lines": len(rows), "usd": sum(float(p["ext_price"] or 0) for p in rows),
            "units": sum(int(p["buy_qty"]) for p in rows)}


def closest_rows(data: ad.Data) -> list[list[str]]:
    return [[ad.refs_text(r["refs"]), r["mpn"], str(r["need"]), str(r["spares"]), str(r["buy_qty"]), ad.fmt(r["jlc_stock"]),
             str(r["held"] or "-"), f"{r['ratio']:.1f} {X}", r["jlc_library"] or "-"] for r in data.closest()]


CLOSEST_HEAD = ["Refs", "Part", "Need", "Spares", "Buy qty", "JLC stock", "Held", "Stock / buy qty", "JLC library"]


def global_rows(data: ad.Data) -> list[list[str]]:
    out = []
    for r in data.of("global-sourcing"):
        p = data.to_buy(r)
        out.append([ad.refs_text(r["refs"]), r["mpn"], f"{r['need']} + {r['spares']}", str(r["held"] or "-"),
                    str(p["buy_qty"]) if p else "0", ad.fmt(r["jlc_stock"]), ad.dk_text(r),
                    ad.usd(r["dk_unit_price"]), "-" if r["lead_weeks"] is None else str(r["lead_weeks"]),
                    p["ext_price"] if p else "-"])
    return out


GLOBAL_HEAD = ["Refs", "Part", "Need + spares", "Held", "To buy", "JLC stock", "DigiKey stock", "DigiKey USD",
               "Lead weeks", "Ext USD"]


def replace_rows(data: ad.Data) -> list[list[str]]:
    return [[ad.refs_text(r["refs"]), r["mpn"], str(r["need"]), ad.fmt(r["jlc_stock"]), ad.dk_text(r),
             r["candidates"] or "none on record", r["note"] or "-"] for r in data.of("needs-replacement")]


REPLACE_HEAD = ["Refs", "Part", "Need", "JLC stock", "DigiKey stock", "Candidates (parts/watch.csv)", "Note"]


def direct_rows(data: ad.Data) -> list[list[str]]:
    out = []
    for r in data.of("digikey-direct"):
        p = data.to_buy(r)
        out.append([ad.refs_text(r["refs"]), r["mpn"], f"{r['need']} + {r['spares']}", ad.dk_text(r),
                    ad.usd(r["dk_unit_price"]), str(p["buy_qty"]) if p else "0", p["ext_price"] if p else "-",
                    "-" if r["lead_weeks"] is None else str(r["lead_weeks"])])
    return out


DIRECT_HEAD = ["Refs", "Part", "Need + spares", "DigiKey stock", "DigiKey USD", "To buy", "Ext USD", "Lead weeks"]


def risk_rows(data: ad.Data) -> list[list[str]]:
    return [[ad.refs_text(r["refs"]), r["mpn"], r["route_label"], r["risk"], ad.fmt(r["jlc_stock"]),
             ad.dk_text(r), r["lifecycle"] or "-"] for r in data.at_risk()]


RISK_HEAD = ["Refs", "Part", "Route", "Why it is at risk", "JLC stock", "DigiKey stock", "Lifecycle"]


def change_rows(data: ad.Data, every: bool = False) -> tuple[list[list[str]], int]:
    rows, other = [], 0
    res, other = data.changes_rows(every)
    for c in res:
        line = data.by_refs.get(c["refs"])
        part = line["mpn"] if line else ""
        old = ad.fmt(ad._int(c["old_stock"])) if c["old_stock"] != "" else "-"
        new = ad.fmt(ad._int(c["new_stock"])) if c["new_stock"] != "" else "-"
        pct = f"{ad._int(c['stock_change_pct'])} %" if c["stock_change_pct"] not in ("", None) else ""
        rows.append([ad.refs_text(c["refs"]), part, c["change"], old, new, pct, line["route_label"] if line else "-"])
    return rows, other


def change_head(data: ad.Data) -> list[str]:
    return ["Refs", "Part", "Change", f"JLC stock {data.prev_name}", f"JLC stock {data.name}", "Move", "Route now"]


def decisions(data: ad.Data) -> list[str]:
    c = data.counts()
    now = data.buy_now()
    usd = sum(float(p["ext_price"] or 0) for p in now)
    rest = jlc_rest(data)
    out = [f"Buy now, {len(now)} lines, about {money(usd)} USD ({', '.join(ad.refs_text(p['refs']) for p in now)}): "
           "the global-sourcing orders and the VCO, whose only source is JLC with a thin stock."]
    if c["needs-replacement"]["lines"]:
        names = [f"{ad.refs_text(r['refs'])} ({r['role']})" for r in data.of("needs-replacement")]
        out.append(f"Decide the {c['needs-replacement']['lines']} lines that need a replacement: {', '.join(names)}. "
                   "The FPGA is the real one; part choice is the user's.")
    out.append(f"The other {rest['lines']} JLC-stock lines ({money(rest['usd'])} USD) go with the assembly order.")
    out.append("Spares and quantities are the user's: change any in parts/spares.csv and rerun "
               "./run parts/sourcing_routes.py --purchase-only")
    out.append("Check each buy-now and at-risk line on the JLC page first: the database is daily and has no pre-order status.")
    return out


# ------------------------------------------------------------------------------ follow-up slides
def issue_text(it: ad.Item) -> str:
    if it.e.get("issue"):
        return it.text("issue")
    r = it.line
    return (f"{r['mpn']}: route {r['route_label']}; need {r['need']} + {r['spares']} spares; JLC {ad.fmt(r['jlc_stock'])}, "
            f"DigiKey {ad.dk_text(r)}.")


def known_text(it: ad.Item) -> str:
    r = it.line
    parts = [f"Route {r['route_label']}: need {r['need']} for {it.data.boards} boards, spares {r['spares']} "
             f"(parts/spares.csv), buy quantity {r['buy_qty']}, {r['held'] or 'none'} held in the JLC library.",
             f"Stock: JLC {ad.fmt(r['jlc_stock'])} (database of {it.data.db}), DigiKey {ad.dk_text(r)} "
             f"({it.data.dk_window()})."]
    if it.e.get("known"):
        parts.append(it.text("known"))
    return " ".join(parts)


def followup_fields(it: ad.Item) -> list[list[str]]:
    return [["Issue", issue_text(it)], ["Why it matters", it.text("why")], ["What is known", known_text(it)],
            ["Ways to close it", it.text("ways")], ["Where it closes", it.text("closes")],
            ["Decision needed", it.text("decision")]]


def item_sources(it: ad.Item) -> list[str]:
    return [it.data.sources_text] + [str(s) for s in it.e.get("sources") or []]


def map_name(it: ad.Item) -> str:
    return f"board_{it.e['key']}.png"


# ------------------------------------------------------------------------------ slides
def title_slide(data: ad.Data) -> dict:
    return {"layout": "title", "title": "Where every 2-RX part comes from", "subtitle": "Prepared by: David Hunt"}


def day_note(data: ad.Data) -> str:
    """How stock is dated on a main slide: the day of the check (the time is in Backup)."""
    return f"Stock of {data.name}: JLC from the daily parts database, DigiKey asked for every line the same day."


def total_usd(data: ad.Data) -> float:
    return sum(v["usd"] for v in data.counts().values())


def purpose_slide(data: ad.Data, items: list[ad.Item]) -> dict:
    now = [it for it in items if it.purchase and it.purchase["buy_now"]]
    glob = [it for it in now if it.line["route"] == "global-sourcing"]
    one = [it for it in now if it.line["route"] != "global-sourcing"]
    flagged = [it for it in items if it.rank() == 2]
    usd = lambda its: sum(float(it.purchase["ext_price"] or 0) for it in its)  # noqa: E731
    c = data.counts()
    asks = []
    if glob:
        asks.append(f"Buy now through JLC global sourcing: {', '.join(it.e['name'] for it in glob)}, about "
                    f"{money(usd(glob))} USD. Recommended: order them together, the ADC has the longest lead.")
    if one:
        asks.append(f"Buy the single-source part with thin stock now: {', '.join(it.e['name'] for it in one)}, about "
                    f"{money(usd(one))} USD. Recommended: buy now, JLC alone has it.")
    if c["needs-replacement"]["lines"]:
        asks.append(f"Choose a replacement for {c['needs-replacement']['lines']} lines that no source holds. "
                    "Recommended: see the slide of each line.")
    asks.append(f"Accept the {len(flagged)} lines flagged only for a missing second source, with no part change. "
                "Recommended: accept; JLC stock is far above the need.")
    asks.append("Keep the spare counts. Recommended: keep; the user changes any in the spares file.")
    bullets = [f"Reviewed: where each of the {len(data.lines)} fitted lines of the 2-RX board comes from for {data.boards} boards "
               f"(JLC stock, JLC global sourcing, replacement, hand-soldered), from the stock check of {data.name}.",
               "Not covered: the shelved board, and which parts the design uses (the changes deck).",
               "Decisions asked, each with the recommendation:"]
    bullets += [f"{i}. {a}" for i, a in enumerate(asks, 1)]
    return {"layout": "bullet", "title": "Purpose and decisions needed", "bullets": bullets,
            "sources": ["parts/out/routes.csv", "parts/out/purchase_list.csv", "analysis/14_parts_availability/actions.yaml"]}


def answer_slide(data: ad.Data) -> dict:
    rows = counts_rows(data)
    c = data.counts()
    return {"layout": "table", "title": f"Bottom line: {c['jlc-stock']['lines']} in stock, {c['global-sourcing']['lines']} "
                                        f"to source, {c['needs-replacement']['lines']} to replace",
            "head": COUNT_HEAD, "rows": rows,
            "widths": [2.3, 0.8, 1.2, 1.2, 1.4, 5.7], "size": 12, "fill": {0: ROUTE_FILL}, "max_h": 4.2,
            "note": f"2-RX, {data.boards} boards, every fitted line in one route; the purchase total is {money(total_usd(data))} USD, "
                    f"of which {len(data.buy_now())} lines are marked buy now and {len(data.at_risk())} are flagged at risk. "
                    f"USD at the unit prices of the check. {day_note(data)}",
            "sources": data.sources_text}


def slide_of(items: list[ad.Item], refs: str) -> str:
    return next((str(FRONT + it.n) for it in items if it.line["refs"] == refs), "-")


def buy_now_slide(data: ad.Data, items: list[ad.Item]) -> dict:
    rest = jlc_rest(data)
    rows = []
    for p in data.buy_now():
        dk = p["dk_stock"] if p["dk_stock"] != "" else ("not listed" if p["dk_checked"] else "not asked")
        rows.append([ad.refs_text(p["refs"]), p["mpn"], f"{p['buy_qty']} (held {p['held']})" if p["held"] else p["buy_qty"],
                     ad.ROUTE_LABEL[p["route"]], f"{p['jlc_db_stock']} / {dk}", p["ext_price"], slide_of(items, p["refs"])])
    usd = sum(float(p["ext_price"] or 0) for p in data.buy_now())
    rows.append(["Total", f"{len(rows)} lines", str(sum(int(p["buy_qty"]) for p in data.buy_now())), "", "", money(usd), ""])
    return {"layout": "table", "title": f"Bottom line (2): buy now, {len(data.buy_now())} lines, {money(usd)} USD",
            "head": ["Refs", "Part", "To buy", "Route", "Stock JLC / DigiKey", "USD", "Slide"], "rows": rows,
            "widths": [1.7, 2.7, 1.3, 2.1, 2.0, 1.0, 0.8], "size": 12, "fill": {3: ROUTE_FILL}, "max_h": 4.4,
            "note": f"The purchase list to act on now. Lines already bought in full are left out. Everything else with route JLC stock "
                    f"goes with the assembly order: {rest['lines']} lines, {rest['units']} units, {money(rest['usd'])} USD. "
                    f"The whole list is in the report appendix. {day_note(data)}",
            "sources": data.sources_text + "; parts/spares.csv; parts/inventory.csv"}


def method_slide(data: ad.Data) -> dict:
    b, f = data.boards, factor()
    return {"layout": "method", "title": "A line takes the first route whose rule holds",
            "steps": [
                {"head": "1. Need", "lines": [f"Refs per board {X} {b} boards", "+ spares from the spares file",
                                              "no default spare count"]},
                {"head": "2. Stock", "lines": ["JLC: database stock + what the JLC library holds",
                                                "DigiKey: asked for every line by part number", "dated: the day of the check"]},
                {"head": "3. Route", "lines": ["First rule that holds, below",
                                               f"At risk: not for new designs, or DigiKey under 2 {X} need",
                                               f"Buy now: DigiKey route, or JLC only and under {f} {X} buy qty"]}],
            "rules": [["JLC stock", "JLC holds the need plus spares", "Bought with the assembly order"],
                      ["JLC global sourcing", "JLC short; global-stock row or DigiKey holds it",
                       "Order now through JLC"],
                      ["Needs a replacement", "neither holds the need plus spares", "The user chooses a part"],
                      ["DigiKey, hand-solder", "hand-soldered (SMA connectors)", "The user buys from DigiKey"]],
            "sources": "parts/sourcing_routes.py (header comment gives the rules); parts/spares.csv; parts/global_stock.csv"}


def route_slides(data: ad.Data) -> list[dict]:
    src = data.sources_text
    c = data.counts()
    out = []
    j = c["jlc-stock"]
    out.append({"layout": "table", "title": f"Route 1, JLC stock: {j['lines']} lines", "head": CLOSEST_HEAD,
                "rows": closest_rows(data), "widths": [2.1, 2.6, 0.7, 0.8, 0.9, 1.3, 0.7, 1.5, 1.4], "size": 11,
                "max_h": 4.6,
                "note": f"The {ad.CLOSEST} JLC-stock lines with the least stock against the buy quantity (the rest have more). "
                        f"{j['bought']} lines are already held in full; {j['to_buy_lines']} go with the assembly order. "
                        f"JLC database of {data.db}.", "sources": src})
    g = c["global-sourcing"]
    out.append({"layout": "table", "title": f"Route 2, global sourcing: {g['lines']} lines", "head": GLOBAL_HEAD,
                "rows": global_rows(data) or [["-", "No line goes through global sourcing"] + ["-"] * (len(GLOBAL_HEAD) - 2)],
                "widths": [1.6, 2.4, 1.2, 0.7, 0.8, 1.0, 1.3, 1.2, 1.1, 1.0], "size": 11,
                "max_h": 3.6,
                "note": f"JLC is short or does not list the part; DigiKey holds the buy quantity ({data.dk_window()}). JLC "
                        "global sourcing: 9 to 20 business days after review, supplier and price in Parts Manager (par-09).",
                "sources": src})
    n = c["needs-replacement"]
    out.append({"layout": "table", "title": f"Route 3, needs a replacement: {n['lines']} lines", "head": REPLACE_HEAD,
                "rows": replace_rows(data) or [["-", "No line needs a replacement", "-", "-", "-", "-", "-"]], "widths": [1.0, 2.6, 0.7, 1.0, 1.1, 3.0, 3.2], "size": 11, "max_h": 3.6,
                "note": "Candidates are the other parts of parts/watch.csv for the same refs, with their drop-in verdict and "
                        "stock of the same check. Choosing one is the user's decision.", "sources": src})
    d = c["digikey-direct"]
    out.append({"layout": "table", "title": f"Route 4, DigiKey, hand-soldered: {d['lines']} line", "head": DIRECT_HEAD,
                "rows": direct_rows(data), "widths": [1.7, 2.6, 1.5, 1.5, 1.3, 1.1, 1.1, 1.8], "size": 12, "max_h": 2.0,
                "note": "The SMA edge-launch connectors are bought by the user from DigiKey and soldered by hand; JLC does not place them.",
                "sources": src})
    return out


def stock_slide(data: ad.Data) -> dict:
    return {"layout": "figure", "title": "Stock against the buy quantity", "figure": "stock_need.png",
            "caption": f"Every line that is not plain JLC stock, the buy-now lines and the at-risk lines: buy quantity "
                       f"(need + spares), JLC stock and DigiKey stock on a log scale. JLC database of {data.db}, "
                       f"DigiKey {data.dk_window()}.",
            "sources": data.sources_text}


def risk_slide(data: ad.Data) -> dict:
    return {"layout": "table", "title": f"At-risk lines: {len(data.at_risk())}", "head": RISK_HEAD, "rows": risk_rows(data),
            "widths": [1.1, 2.6, 1.9, 3.4, 1.0, 1.4, 1.1], "size": 11, "fill": {2: ROUTE_FILL}, "max_h": 3.0,
            "note": f"At risk whatever the route: not for new designs, or DigiKey stock known and under 2 {X} the need. "
                    "Each has a follow-up slide.", "sources": data.sources_text}


def deck_evidence(it: ad.Item) -> str:
    """The Evidence row of a follow-up slide: the numbers with the day of the check (no time) and what is known."""
    r = it.line
    parts = [f"Route {r['route_label']}: need {r['need']} for {it.data.boards} boards, spares {r['spares']}, buy quantity "
             f"{r['buy_qty']}, {r['held'] or 'none'} held in the JLC library. Stock of {it.data.name}: JLC {ad.fmt(r['jlc_stock'])}, "
             f"DigiKey {ad.dk_text(r)}."]
    if it.e.get("known"):
        parts.append(it.text("known"))
    return " ".join(parts)


def deck_fields(it: ad.Item) -> list[list[str]]:
    """Finding, why it matters, evidence, options, recommendation, status (docs/design-review-decks.md)."""
    return [["Finding", issue_text(it)], ["Why it matters", it.text("why")], ["Evidence", deck_evidence(it)],
            ["Options", it.text("ways")], ["Recommendation", it.text("decision")],
            ["Status", f"{it.pill()}. {it.text('closes')}"]]


def item_slide(it: ad.Item) -> dict:
    return {"layout": "followup", "tag": f"Line {it.n}", "title": it.text("title"), "fields": deck_fields(it),
            "figure": map_name(it), "fig_w": 3.2, "pill": it.pill(), "sources": item_sources(it)}


def changes_rows_deck(data: ad.Data) -> list[list[str]]:
    """Every change worth a row: the FPGA bought, then the lines under 100 x need that moved, then the new lines."""
    res, _ = data.changes_rows()
    moved, new = [], []
    for c in res:
        if c["refs"] == "U30":
            continue
        line = data.by_refs.get(c["refs"])
        old = ad.fmt(ad._int(c["old_stock"])) if c["old_stock"] != "" else "-"
        cur = ad.fmt(ad._int(c["new_stock"])) if c["new_stock"] != "" else "-"
        pct = f"{ad._int(c['stock_change_pct'])} %" if c["stock_change_pct"] not in ("", None) else ""
        row = [ad.refs_text(c["refs"]), line["mpn"] if line else "", c["change"], old, cur, pct, line["route_label"] if line else "-"]
        (new if c["change"] == "new line" else moved).append(row)
    u30 = data.by_refs.get("U30")
    head = []
    if u30 and u30["held"]:
        head = [["U30", u30["mpn"], f"bought, {u30['held']} held", "0", ad.fmt(u30["jlc_stock"]), "", u30["route_label"]]]
    return head + moved + new


def changes_slides(data: ad.Data) -> list[dict]:
    """The main slide (12 rows) and, when more rows exist, the rest in Backup."""
    if not data.prev_name or not data.changes:
        return [{"layout": "bullet", "title": "What changed since the last check",
                 "bullets": ["First check of the 2-RX: nothing to compare yet."], "sources": data.sources_text}]
    rows = changes_rows_deck(data)
    _, other = data.changes_rows()
    p, s = data.prev_name, data.name
    common = {"layout": "table", "head": change_head(data), "widths": [1.6, 2.7, 1.9, 1.7, 1.7, 1.0, 2.0], "size": 12,
              "fill": {6: ROUTE_FILL}, "max_h": 5.2,
              "sources": data.sources_text + f"; parts/out/availability/{s}/changes.csv; parts/inventory.csv"}
    tail = (f" {other} more lines moved by 20 % or more, all with over 100 {X} need; every change is in the report appendix."
            if other else "")
    main = dict(common, title=f"The FPGA is bought; {len(rows) - 1} other lines changed", rows=rows[:MAIN_ROWS],
                note=f"Since the check of {p}: new lines, and lines whose stock moved by 20 % or more while under 100 {X} need, 2-RX only (checks of {s} "
                     f"and {p}). The FPGA row is the user's purchase of 2026-12-08, recorded after that check.{tail}")
    out = [main]
    if len(rows) > MAIN_ROWS:
        out.append(dict(common, title=f"What changed since {p} (continued)", rows=rows[MAIN_ROWS:], size=12))
    return out


def changes_slide(data: ad.Data) -> dict:
    return changes_slides(data)[0]


def risk_actions_slide(data: ad.Data, items: list[ad.Item]) -> dict:
    now = [it for it in items if it.purchase and it.purchase["buy_now"] and it.line["route"] == "global-sourcing"]
    one = [it for it in items if it.purchase and it.purchase["buy_now"] and it.line["route"] != "global-sourcing"]
    flagged = [it for it in items if it.rank() == 2 and it.purchase is not None]
    drops = sorted({c["refs"] for c in data.changes if c["change"] == "changed" and c.get("under_100x") == "yes"
                    and c["refs"] != "U30" and (ad._int(c["stock_change_pct"]) or 0) <= -50
                    # a line held or ordered in full (parts/inventory.csv) has nothing left to buy early
                    and c["refs"] in data.by_refs and data.to_buy(data.by_refs[c["refs"]]) is not None})
    rows = []
    if now:
        rows.append([f"Orders through JLC global sourcing: {', '.join(it.e['name'] for it in now)}", "You",
                     "Place them together, the ADC first", "Before the assembly order"])
    for it in one:
        rows.append([f"{it.e['name']}: single source, {ad.fmt(it.line['jlc_stock'])} left at JLC", "You",
                     f"Buy the {it.purchase['buy_qty']} into the JLC library, or accept the risk", "Now"])
    for it in items:
        if it.line["route"] == "needs-replacement":
            rows.append([f"{it.e['name']}: no source holds it", "You", "Choose a replacement part", "Before order"])
    rows.append([f"{len(flagged)} lines with no DigiKey stock, JLC far above the need", "You",
                 "Accept the flag; no part change is proposed", "Before the assembly order"])
    if drops:
        rows.append([f"JLC stock fell by half or more on {', '.join(ad.refs_text(r) for r in drops)}", "You",
                     "Check the JLC page and buy early if needed", "Before the assembly order"])
    rows.append(["Stock moves daily and the JLC database lags the site", "Analysis", "Rerun the stock check, then the JLC page for each line above",
                 "Before the order"])
    u30 = next((it.line for it in items if it.line["refs"] == "U30" and it.purchase is None), None)
    if u30:
        rows.append([f"The FPGA is bought: {u30['held']} held for a need of {u30['need']}", "You",
                     "Keep them in the JLC library until assembly", "Done 2026-12-08"])
    rows.append(["Spare counts", "You", "Change any in the spares file and rerun the purchase list", "Before the order"])
    return {"layout": "table", "title": f"Risks and actions: {len(rows)} items before the order",
            "head": ["Open item", "Owner", "What closes it", "By when"], "rows": rows,
            "widths": [4.6, 1.2, 5.0, 1.8], "size": 12, "max_h": 5.6, "sources": data.sources_text}


def backup_slide() -> dict:
    return {"layout": "bullet", "title": "Backup",
            "bullets": ["The check times, one table per route, stock against need, the at-risk lines, the shelved board and how to reproduce."]}


def provenance_slide(data: ad.Data) -> dict:
    return {"layout": "bullet", "title": "When the stock was checked",
            "bullets": [f"JLC stock: the parts database of {data.db}, a daily snapshot that can lag the JLC site.",
                        f"DigiKey stock: live answers, {data.dk_window()}.",
                        f"Stock check {data.name}: {data.check_window()}; the check before it is {data.prev_name or 'none'}.",
                        "The FPGA purchase (2026-12-08, user-reported) is recorded after the check; the route table counts the held parts."],
            "sources": data.sources_text}


def shelved_slide() -> dict:
    return {"layout": "bullet", "title": "The 1-RX board is shelved",
            "bullets": [SHELVED],
            "sources": ["docs/directives/par-21.md"]}


def rerun_slide() -> dict:
    return {"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Check the stock again", "cmd": "./run parts/availability_report.py --refresh && ./run parts/watch.py",
         "why": "Downloads today's JLC database, asks DigiKey (keys in .env, never printed) and writes a new dated folder under "
                "parts/out/availability/."},
        {"n": 2, "head": "Recompute the routes and the purchase list", "cmd": "./run parts/sourcing_routes.py --live",
         "why": "Writes parts/out/routes.csv and parts/out/purchase_list.csv and refreshes the table in docs/par-03-choices.md."},
        {"n": 3, "head": "Rebuild this report", "cmd": "./run tools/build_report.py analysis/14_parts_availability",
         "why": "No circuit and no GUI model here; the board maps are drawn headless from kicad/. Runbook: "
                "analysis/14_parts_availability/README.md."}],
        "sources": "analysis/14_parts_availability/README.md; MANUAL.md (parts/sourcing_routes.py)"}


def slides(data: ad.Data, items: list[ad.Item]) -> list[dict]:
    out = [title_slide(data), purpose_slide(data, items), answer_slide(data), buy_now_slide(data, items), method_slide(data)]
    assert len(out) == FRONT
    out += [item_slide(it) for it in items]
    out += changes_slides(data)[:1] + [risk_actions_slide(data, items), backup_slide(), provenance_slide(data)]
    out += changes_slides(data)[1:]
    out += route_slides(data)
    out += [stock_slide(data), risk_slide(data), shelved_slide(), rerun_slide()]
    return out


def render(data: ad.Data, items: list[ad.Item]) -> str:
    head = ("# Written by deck_gen.py (called from figures.py) from parts/out/routes.csv, the purchase list and "
            "actions.yaml; edit those, not this file.\n")
    body = yaml.safe_dump({"template": TEMPLATE, "standard": "design-review", "reference": True, "targets": False,
                           "slides": slides(data, items)}, sort_keys=False,
                          allow_unicode=True, width=10_000)
    return head + body


def write(data: ad.Data, items: list[ad.Item]) -> int:
    text = render(data, items)
    p = HERE / "deck.yaml"
    if not p.is_file() or p.read_text() != text:
        p.write_text(text)
    return text.count("\n- layout:")


def main() -> None:
    data = ad.load()
    items = ad.items_or_die(data, warn=lambda m: print(m, file=sys.stderr))
    print(f"deck.yaml: {write(data, items)} slides")


if __name__ == "__main__":
    main()
