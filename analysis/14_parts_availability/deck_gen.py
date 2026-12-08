"""par-14, reworked by par-21 step 5: the slide list (deck.yaml) of the sourcing deck, made from
parts/out/routes.csv, the purchase list, the latest snapshot and actions.yaml.

deck.yaml is written by figures.py (which calls `write`) on every build, so it cannot drift from
the data; do not edit it by hand. `python deck_gen.py` writes it alone.

Order: title; the answer (three counts per route and the purchase list); the buy-now part of the
purchase list; how a line gets its route; one section per route (JLC stock, global sourcing,
needs a replacement, DigiKey direct); the at-risk lines; one follow-up slide per actions.yaml
entry; what changed since the previous stock check; the open decisions; how to reproduce. The
full tables (every line, the whole purchase list, every change) are in the report's appendix and
in parts/out/*.csv, not in the deck, which stays under 30 slides.
The 1-RX is shelved (2026-12-08): the answer slide says so in one line, nothing else names it.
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
MAX_SLIDES = 30
X = "×"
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
    return {"layout": "title", "title": "Sourcing by route for the FMCW3 2-RX board",
            "subtitle": f"Stock check of {data.check_window()}: what is in JLC stock, what to buy now through JLC global "
                        f"sourcing, what needs a replacement, and the purchase list for {data.boards} boards",
            "subtitle_pt": 22}


def answer_slide(data: ad.Data) -> dict:
    return {"layout": "table", "title": answer_title(data), "head": COUNT_HEAD, "rows": counts_rows(data),
            "widths": [2.3, 0.8, 1.2, 1.2, 1.4, 5.7], "size": 12, "fill": {0: ROUTE_FILL}, "max_h": 4.2,
            "note": f"2-RX, {data.boards} boards, every fitted line in one route; {len(data.buy_now())} lines are marked buy now "
                    f"and {len(data.at_risk())} are at risk. USD at the unit prices of the check (JLC at quantity 1, "
                    f"DigiKey at the quantity asked). Stock: JLC database of {data.db}, DigiKey {data.dk_window()}. "
                    f"{SHELVED}",
            "sources": data.sources_text}


def buy_now_slide(data: ad.Data) -> dict:
    rest = jlc_rest(data)
    return {"layout": "table", "title": "Purchase list: buy now", "head": BUY_HEAD, "rows": buy_now_rows(data),
            "widths": [1.5, 2.6, 1.3, 0.8, 1.9, 1.5, 0.9, 0.9, 1.0], "size": 11, "fill": {4: ROUTE_FILL}, "max_h": 3.4,
            "note": f"Lines already bought in full are left out (parts/inventory.csv). Everything else with route JLC stock "
                    f"goes with the assembly order: {rest['lines']} lines, {rest['units']} units, {money(rest['usd'])} USD. "
                    "The whole list is in the report appendix and in parts/out/purchase_list.csv.",
            "sources": data.sources_text + "; parts/spares.csv; parts/inventory.csv"}


def method_slide(data: ad.Data) -> dict:
    b, f = data.boards, factor()
    return {"layout": "method", "title": "How a line gets its route",
            "steps": [
                {"head": "1. Need", "lines": [f"Refs per board {X} {b} boards", "+ spares from parts/spares.csv",
                                              "no default spare count"]},
                {"head": "2. Stock", "lines": ["JLC: database stock + what the JLC library holds",
                                                "DigiKey: asked for every line by MPN", "dated: see the answer slide"]},
                {"head": "3. Route", "lines": ["First rule that holds, below",
                                               f"At risk: not for new designs, or DigiKey under 2 {X} need",
                                               f"Buy now: DigiKey route, or JLC only and under {f} {X} buy qty"]}],
            "rules": [["JLC stock", "JLC holds the need plus spares", "Bought with the assembly order"],
                      ["JLC global sourcing", "JLC short, DigiKey holds the need plus spares", "Order now through JLC"],
                      ["Needs a replacement", "neither holds the need plus spares", "The user chooses a part"],
                      ["DigiKey, hand-solder", "hand-soldered (SMA connectors)", "The user buys from DigiKey"]],
            "sources": "parts/sourcing_routes.py (header comment gives the rules); parts/spares.csv"}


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
                "rows": global_rows(data), "widths": [1.6, 2.4, 1.2, 0.7, 0.8, 1.0, 1.3, 1.2, 1.1, 1.0], "size": 11,
                "max_h": 3.6,
                "note": f"JLC is short or does not list the part; DigiKey holds the buy quantity ({data.dk_window()}). JLC "
                        "global sourcing: 9 to 20 business days after review, supplier and price in Parts Manager (par-09).",
                "sources": src})
    n = c["needs-replacement"]
    out.append({"layout": "table", "title": f"Route 3, needs a replacement: {n['lines']} lines", "head": REPLACE_HEAD,
                "rows": replace_rows(data), "widths": [1.0, 2.6, 0.7, 1.0, 1.1, 3.0, 3.2], "size": 11, "max_h": 3.6,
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


def item_slide(it: ad.Item) -> dict:
    marks = ", ".join(m.replace("needs a replacement", "replace") for m in it.marks())
    return {"layout": "followup", "title": f"{it.n}. {it.e['name']}: follow-up, {it.text('followup_title')}",
            "tag": marks.capitalize() if marks else "Open follow-up", "fields": followup_fields(it),
            "figure": map_name(it), "fig_w": 3.2, "sources": item_sources(it)}


def changes_slide(data: ad.Data) -> dict:
    if not data.prev_name or not data.changes:
        return {"layout": "bullet", "title": "What changed since the last check",
                "bullets": ["First check of the 2-RX: nothing to compare yet."], "sources": data.sources_text}
    rows, other = change_rows(data)
    p, s = data.prev_name, data.name
    tail = (f" {other} more lines moved by 20 % or more, all with over 100 {X} need; every change is in the report appendix."
            if other else "")
    return {"layout": "table", "title": f"What changed since {p}", "head": change_head(data), "rows": rows,
            "widths": [1.6, 2.7, 1.3, 1.9, 1.9, 1.0, 2.2], "size": 11, "fill": {6: ROUTE_FILL}, "max_h": 5.0,
            "note": f"New or removed lines, and lines whose stock moved by 20 % or more while under 100 {X} need, 2-RX only "
                    f"(snapshot {s} against {p}; stock moves from the JLC database, the earlier check is dated {p}).{tail}",
            "sources": data.sources_text + f"; parts/out/availability/{s}/changes.csv"}


def decisions_slide(data: ad.Data) -> dict:
    return {"layout": "bullet", "title": "Open decisions and next actions", "bullets": decisions(data),
            "sources": data.sources_text}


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
    out = [title_slide(data), answer_slide(data), buy_now_slide(data), method_slide(data)]
    out += route_slides(data)
    out += [stock_slide(data), risk_slide(data)]
    out += [item_slide(it) for it in items]
    out += [changes_slide(data), decisions_slide(data), rerun_slide()]
    return out


def render(data: ad.Data, items: list[ad.Item]) -> str:
    head = ("# Written by deck_gen.py (called from figures.py) from parts/out/routes.csv, the purchase list and "
            "actions.yaml; edit those, not this file.\n")
    body = yaml.safe_dump({"template": TEMPLATE, "targets": False, "slides": slides(data, items)}, sort_keys=False,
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
