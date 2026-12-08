"""par-13 step 6, condensed by par-21 step 5: the deck slide list (deck.yaml) of the final parts deck,
made from the records.

deck.yaml is written by figures.py (which calls `write`) on every build, so it cannot drift from
decisions.yaml; do not edit it by hand. Run `python deck_gen.py` to write it alone.

Order (at most 30 slides; the report, writeup.md, keeps every item in full: options, analysis,
schematic, record and follow-ups):
  title; the answer (the sourcing route of every 2-RX line, from parts/out/routes.csv) and the
  buy-now part of the purchase list; the decisions of 2026-12-03 and 2026-12-08 with why and fallback;
  design targets in plain words; the three-page outline (same on both boards, differs by board,
  other changes and the follow-up table) with the route of each decision; then one slide per item
  of the 2-RX (summary, board map and route); one slide for the 1-RX items, shelved on 2026-12-08;
  how to reproduce.
Every number on a slide is typed in decisions.yaml next to its source, read from the route files
(dated by the stock check) or from the target set.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import targets as tg  # noqa: E402
import route_data as rd  # noqa: E402

TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"
MAX_SLIDES = 30
BOARD = {"2rx": "2-RX", "1rx": "1-RX"}
PAGES = {
    1: "Outline (1 of 3): same change on both boards",
    2: "Outline (2 of 3): decisions that differ by board",
    3: "Outline (3 of 3): other changes, and follow-ups",
}
ROW_H = {1: 0.6, 2: 0.5, 3: 0.5}
OUTLINE_HEADS = ["#", "Decision", "Boards", "Board change", "Route, 2026-12-08"]
ROUTE_FILL = {"JLC stock": "good", "JLC global sourcing": "orange", "Needs a replacement": "bad",
              "DigiKey, hand-solder": "lilac"}
SHELVED_NOTE = ("The 1-RX is shelved (the user, 2026-12-08): its sections stay in the report as the record, marked "
                "shelved; nothing is bought for it.")

# design targets in plain words: key -> (label, value text)
LABELS = {
    "freq_min_ghz": ("Lowest chirp frequency", lambda v: f"{v:.2f} GHz"),
    "freq_max_ghz": ("Highest chirp frequency", lambda v: f"{v:.2f} GHz"),
    "chirp_bandwidth_hz": ("Chirp bandwidth", lambda v: f"{v / 1e6:.0f} MHz"),
    "if_min_hz": ("Lowest IF frequency (at most)", lambda v: f"{v / 1e3:g} kHz"),
    "if_max_hz": ("Largest IF frequency (required)", lambda v: f"{v / 1e6:g} MHz"),
    "if_max_stretch_hz": ("Largest IF frequency (stretch)", lambda v: f"{v / 1e6:g} MHz"),
    "sample_rate_hz": ("ADC sample rate (at least)", lambda v: f"{v / 1e6:g} MS/s"),
    "ambient_min_c": ("Ambient, required, low", lambda v: f"{v:g} C"),
    "ambient_max_c": ("Ambient, required, high", lambda v: f"{v:g} C"),
    "ambient_goal_min_c": ("Ambient, goal, low", lambda v: f"{v:g} C"),
    "ambient_goal_max_c": ("Ambient, goal, high", lambda v: f"{v:g} C"),
    "supply_nominal_v": ("12 V input, nominal", lambda v: f"{v:g} V"),
    "supply_tolerance_pct": ("12 V input, tolerance", lambda v: f"+/-{v:g} %"),
    "supply_current_goal_a": ("12 V current, goal", lambda v: f"{v:g} A"),
    "supply_current_report_a": ("12 V current, report above", lambda v: f"{v:g} A"),
    "board_growth_mm": ("Board growth allowed", lambda v: f"up to {v:g} mm"),
    "platform_speed_ms": ("Platform speed (planning)", lambda v: f"{v:g} m/s"),
    "tx_power_dbm": ("Transmit power", lambda v: f"{v:g} dBm ({10 ** (v / 10):.0f} mW)"),
    "tx_rx_isolation_db": ("TX-to-RX antenna isolation", lambda v: f"{v:g} dB"),
    "board_quantity": ("Boards to build", lambda v: f"{v:g} of each board"),
    "max_range_m": ("Maximum detection range", lambda v: f"{v / 1000:g} km"),
    "chirp_duration_s": ("Chirp duration", lambda v: f"{v * 1e3:g} ms"),
    "antenna_gain_dbi": ("Antenna gain", lambda v: f"{v:g} dBi"),
}


def chips(v):
    """One chip value, or one per board ('2-RX: ...', '1-RX: ...') where the boards differ."""
    if isinstance(v, dict):
        return [f"{BOARD[k]}: {x}" for k, x in v.items()]
    return v


def is_shelved(it: dict) -> bool:
    return bool(it.get("shelved"))


def item_refs_2rx(it: dict) -> list[str]:
    return [str(r) for r in (it.get("refs") or {}).get("2rx", [])]


def route_chips(it: dict, rt: rd.Routes) -> list[str]:
    """The route chips of an item: its 2-RX refs' sourcing routes (worst first, two at most), or Not bought."""
    return [rd.SHELVED_CHIP] if is_shelved(it) else rt.chips(item_refs_2rx(it))


def route_text(it: dict, rt: rd.Routes) -> str:
    return rd.item_text(rt, it)


def targets_slide(ts: dict) -> dict:
    rows = []
    for grp, head in (("design", "Required: what the board must do"), ("performance", "Optional: performance goals")):
        if not ts.get(grp):
            continue
        rows.append([head, "", ""])
        for k, p in ts[grp].items():
            lab, fmt = LABELS.get(k, (k, lambda v: f"{v:g}"))
            rows.append([lab, fmt(p["value"]), k])
        if grp == "design":
            rows.append(["Range resolution", f"{tg.range_resolution_m(ts):.2f} m", "derived: c / (2 x bandwidth)"])
    by = {s: [k for k, p in tg.params(ts).items() if p["status"] == s] for s in tg.STATUSES}
    note = (f"Target set {ts['name']}. Set by the user (or derived from set values): "
            f"{', '.join(by['set'] + by['derived']) or 'none'}. "
            f"Open (the user's link budget, placeholders): {', '.join(by['open']) or 'none'}. "
            f"Assumed until set: {', '.join(by['assumed']) or 'none'}.")
    return {"layout": "table", "targets": True, "title": "Design targets", "head": ["Target", "Value", "Parameter name"],
            "rows": rows, "widths": [4.9, 3.6, 4.1], "size": 13, "max_h": 5.4,
            "fill": {0: {"Required": "neutral", "Optional": "neutral"}}, "note": note,
            "sources": [f"analysis/targets/{ts['name']}.yaml"]}


# ------------------------------------------------------------------------------ the answer
def money(v: float) -> str:
    return f"{v:,.2f}"


def answer_title(rt: rd.Routes) -> str:
    c = rt.counts()
    return (f"In JLC stock {c['jlc-stock']['lines']}, to source {c['global-sourcing']['lines']}, "
            f"to replace {c['needs-replacement']['lines']}")


def counts_rows(rt: rd.Routes) -> list[list[str]]:
    c = rt.counts()
    rows = [[rd.LABEL[k], str(c[k]["lines"]), str(c[k]["to_buy"]), str(c[k]["units"]), money(c[k]["usd"])]
            for k in rd.ROUTES]
    rows.append(["All", str(sum(x["lines"] for x in c.values())), str(sum(x["to_buy"] for x in c.values())),
                 str(sum(x["units"] for x in c.values())), money(sum(x["usd"] for x in c.values()))])
    return rows


COUNT_HEAD = ["Route", "Lines", "Lines to buy", "Units to buy", "USD"]


def buy_now_rows(rt: rd.Routes) -> list[list[str]]:
    out = []
    for p in rt.buy_now():
        dk = p["dk_stock"] if p["dk_stock"] != "" else "no answer"
        out.append([p["refs"].replace(";", ", "), p["mpn"], p["buy_qty"], rd.LABEL[p["route"]],
                    f"{p['jlc_db_stock']} / {dk}", p["unit_price"], p["ext_price"]])
    return out


BUY_HEAD = ["Refs", "Part", "To buy", "Route", "Stock JLC / DigiKey", "Unit USD", "Ext USD"]


def answer_slides(rt: rd.Routes) -> list[dict]:
    src = ["parts/out/routes.csv", "parts/out/purchase_list.csv", "docs/par-03-choices.md (purchase list)"]
    return [
        {"layout": "table", "title": answer_title(rt), "head": COUNT_HEAD, "rows": counts_rows(rt),
         "widths": [3.6, 1.4, 1.8, 1.8, 2.0], "size": 14, "fill": {0: ROUTE_FILL}, "max_h": 3.6,
         "note": f"Lines of the 2-RX, 3 boards, each in one route (the three routes of the 2026-12-03 sourcing rule, and the "
                 f"hand-soldered SMAs). Stock: {rt.stamp()}. {SHELVED_NOTE} Report 14 has every route in full.",
         "sources": src},
        {"layout": "table", "title": "Purchase list: buy now", "head": BUY_HEAD, "rows": buy_now_rows(rt),
         "widths": [1.8, 3.0, 1.0, 2.4, 2.0, 1.2, 1.2], "size": 12, "max_h": 3.4, "fill": {3: ROUTE_FILL},
         "note": "Global-sourcing lines, and the VCO whose only source is JLC with a thin stock. Everything else with the route "
                 "JLC stock goes with the assembly order; the whole list, with quantities, spares, stock and price, is in "
                 "parts/out/purchase_list.csv and report 14. Spares are the user's (parts/spares.csv).",
         "sources": src},
    ]


def decisions_slide(dec: dict) -> dict:
    rows = [[d["date"] if isinstance(d["date"], str) else d["date"].isoformat(), d["title"] + ". " + d["decision"], d["why"],
             d["fallback"]] for d in dec["sourcing"]]
    return {"layout": "table", "title": "Decisions of 2026-12-03 and 2026-12-08", "head": ["Date", "Decision", "Why", "Fallback"],
            "rows": rows, "widths": [1.0, 4.6, 3.8, 3.2], "size": 10, "max_h": 5.4,
            "note": "Each decision with its reason and its fallback; the items they touch are 3, 6, 10, 12, 13 and 14 to 18.",
            "sources": sorted({s for d in dec["sourcing"] for s in d.get("sources") or []})}


# ------------------------------------------------------------------------------ outline and items
def outline_slides(items: list[dict], rt: rd.Routes) -> list[dict]:
    out = []
    for page in (1, 2, 3):
        rows, last = [], None
        for it in items:
            if it["page"] != page:
                continue
            sec = it.get("section")
            if sec and sec != last:
                rows.append({"section": sec})
                last = sec
            rows.append({"n": it["id"], "title": it["title"], "why": it["reason"], "boards": it["boards"],
                         "change": chips(it["board_change"]), "bought": route_chips(it, rt)})
        sl = {"layout": "outline", "title": PAGES[page], "rows": rows, "row_h": ROW_H[page], "heads": OUTLINE_HEADS}
        if page == 3:
            by_id = {it["id"]: it for it in items}
            sl["followups"] = {
                "heading": "Follow-ups that come out of these decisions",
                "note": "(each is in the report, in the section of its item)",
                "head": ["Follow-up", "From item", "Where it is closed"],
                "rows": [{"what": fu["outline"], "frm": str(it["id"]),
                          "where": fu["closes_short"] if not is_shelved(by_id[it["id"]]) or "shelved" in fu["closes_short"]
                          else f"{fu['closes_short']} (shelved)"}
                         for it in items for fu in it.get("followups") or []]}
        out.append(sl)
    return out


def fig(name: str) -> str:
    return name if "/" in name else f"{name}.png"


def item_slide(it: dict, rt: rd.Routes) -> dict:
    """The summary slide of an item with its Route row: the first slide of the item as before par-21; the options,
    analysis, schematic and follow-up slides are in the report."""
    n = it["id"]
    stitle = it.get("slide_title") or it["title"]
    sm = it["summary"]
    rtxt = route_text(it, rt)
    if "rows" in sm:
        bm = sm["board_map"]
        return {"layout": "summary", "title": f"{n}. {stitle}", "rows": [list(r) for r in sm["rows"]],
                "figure": fig(bm["figure"]), "caption": bm["note"] + " Route: " + rt.short(item_refs_2rx(it)) + ".",
                "sources": sm["sources"]}
    bullets = list(sm["bullets"]) + [f"Route: {rtxt}"]
    if sm.get("figure"):
        sl = {"layout": "figure", "title": f"{n}. {stitle}", "figure": fig(sm["figure"]), "bullets": bullets,
              "sources": sm["sources"]}
        if sm.get("width"):
            sl["width"] = sm["width"]
        return sl
    return {"layout": "bullet", "title": f"{n}. {stitle}", "bullets": bullets, "sources": sm["sources"]}


def shelved_slide(items: list[dict], dec: dict) -> dict:
    rows = [[str(it["id"]), it["title"], it["reason"], "; ".join(it.get("decided") or [])[:90]] for it in items if is_shelved(it)]
    d = next(d for d in dec["sourcing"] if d["id"] == "shelved")
    return {"layout": "table", "title": "The 1-RX items, shelved 2026-12-08", "head": ["Item", "Decision", "What it was", "Decided"],
            "rows": rows, "widths": [0.7, 4.3, 5.1, 2.5], "size": 11, "max_h": 4.4,
            "note": d["decision"] + " In the other items the 1-RX parts of the section are history.",
            "sources": ["analysis/13_parts_final/decisions.yaml", "docs/directives/rx1-07.md"]}


def title_slide(dec: dict) -> dict:
    review = sorted({r for it in dec["items"] for r in it.get("awaiting_review") or []})
    pending = [str(it["id"]) for it in dec["items"] if it.get("status") == "pending review"]
    sub = ("2-RX board: how every part is sourced, and the parts decisions with their reasons and fallbacks. The 1-RX is "
           f"shelved since 2026-12-08. Records as of {dec['as_of']}.")
    if review:
        sub += f" Not accepted yet: {', '.join(review)}, marked where used."
    if pending:
        sub += f" Pending review: item {', '.join(pending)}."
    return {"layout": "title", "title": "Final parts for the FMCW3 radar boards (Rev A)", "subtitle": sub,
            "subtitle_pt": 20}


def slides(dec: dict, ts: dict, manifest: dict, rt: rd.Routes | None = None) -> list[dict]:
    rt = rt or rd.load()
    items = dec["items"]
    out = [title_slide(dec)] + answer_slides(rt) + [decisions_slide(dec), targets_slide(ts)] + outline_slides(items, rt)
    out += [item_slide(it, rt) for it in items if not is_shelved(it)]
    out.append(shelved_slide(items, dec))
    out.append(reproduce_slide())
    return out


def reproduce_slide() -> dict:
    """The "How to reproduce" slide (par-19): rebuild, the checks, the GUI, the runbook."""
    return {"layout": "steps", "title": "How to reproduce",
            "steps": [
                {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/13_parts_final",
                 "why": "Runs figures.py (board and sheet images by kicad-cli and pcbnew, tables) and deck_gen.py; writes reports/13_parts_final.pdf, .pptx, _ppt.pdf. The routes come from parts/out/routes.csv."},
                {"n": 2, "head": "No circuit simulation: check the records the deck is made from",
                 "cmd": "./run parts/final_parts.py --check --offline",
                 "why": "Every changed row of parts/final_parts.csv is in one item of decisions.yaml and agrees with both schematics and the manifest. Tests: tests/test_final_parts.py, test_par13_deck.py, test_par13_figures.py."},
                {"n": 3, "head": "Open it in a GUI: the KiCad editors on the host",
                 "cmd": "kicad/fmcw3.kicad_pcb and kicad/fmcw3.kicad_sch (the 1-RX project kicad-1rx/ is shelved)",
                 "why": "Find the reference of an item in decisions.yaml. Runbook: analysis/13_parts_final/README.md."}],
            "sources": ["analysis/13_parts_final/README.md"]}


def render(dec: dict, ts: dict, manifest: dict, rt: rd.Routes | None = None) -> str:
    head = ("# Written by deck_gen.py (called from figures.py) from decisions.yaml and parts/out/routes.csv; edit those, not this file.\n")
    body = yaml.safe_dump({"template": TEMPLATE, "slides": slides(dec, ts, manifest, rt)}, sort_keys=False,
                          allow_unicode=True, width=10_000)
    return head + body


def write(dec: dict, ts: dict, manifest: dict) -> int:
    text = render(dec, ts, manifest)
    p = HERE / "deck.yaml"
    if not p.is_file() or p.read_text() != text:
        p.write_text(text)
    return text.count("\n- layout:") + text.count("\n  - layout:")


def main() -> None:
    dec = yaml.safe_load((HERE / "decisions.yaml").read_text())
    ts = tg.load(os.environ.get("FMCW_TARGETS", "default"))
    mf = HERE / "build" / "figures.json"
    manifest = json.loads(mf.read_text()) if mf.is_file() else {}
    n = write(dec, ts, manifest)
    print(f"deck.yaml: {n} slides")


if __name__ == "__main__":
    main()
