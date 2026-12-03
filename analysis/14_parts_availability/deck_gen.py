"""par-14 step 3: the slide list (deck.yaml) of the parts-availability deck, made from the latest
snapshot and actions.yaml.

deck.yaml is written by figures.py (which calls `write`) on every build, so it cannot drift from
the snapshot or from actions.yaml; do not edit it by hand. `python deck_gen.py` writes it alone.

Order, as in the Rev A mockup (docs/references/par-14-revA/):
  title; at a glance; how each line is checked; outline of the lines that need a decision;
  stock margin of every line; one section per actions.yaml entry that covers a flagged line or
  shared part (summary with board map, need-against-stock chart or schematic, follow-up);
  closest calls; both boards on the same JLC stock; parts bought outside JLC stock; changes
  since the previous snapshot; how to rerun; appendix of every line per board.
The text builders here (summary rows, follow-up fields, table rows) are used by writeup_gen.py
too, so the deck and the PDF say the same.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import avail_data as ad  # noqa: E402

TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"
BOARD = ad.BOARD
OUTLINE_ROWS = 4          # outline rows per slide (as the mockup); more lines take a second outline slide
STATUS_FILL = {"cannot": "bad", "no spare": "orange", "low": "warn", "no stock": "lavender", "in stock": "good"}
HOW_FILL = {"jlc stock (pre": "good", "jlc global": "orange", "digikey": "lilac"}
X = "×"              # multiplication sign


def factor() -> int:
    return ad.av.THIN_FACTOR + 1


def refs_text(refs: str) -> str:
    return refs.replace(";", ", ")


def yaml_list(v) -> list[str]:
    """A chip value (one label, or a list of them) as a list."""
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


# ------------------------------------------------------------------------------ figure names
def chart_name(it: ad.Item) -> str:
    """The figure beside the summary: a schematic crop, the need against stock of the section's
    line, or both boards' need against the one stock; '' when there is none to draw."""
    if it.e.get("schematic"):
        return f"sch_{it.e['key']}.png"
    p = it.primary
    if p is not None and p in it.flagged and p["stock"] is not None:
        return f"stock_{it.e['key']}.png"
    if it.shared_flagged and it.shared["stock"] is not None:
        return f"stock_shared_{it.e['key']}.png"
    return ""


def map_name(it: ad.Item) -> str:
    return f"board_{it.e['key']}.png"


# ------------------------------------------------------------------------------ text builders
def status_sentence(data: ad.Data, r: dict) -> str:
    st, f = r["status"], factor()
    if st == "cannot-build":
        return (f"{data.label(st)}: {ad.fmt(r['stock'])} against the {r['build_need']} placed on "
                f"{data.boards} boards.")
    if st == "no-spare":
        return (f"No spare: the {r['build_need']} placed on {data.boards} boards are covered; "
                f"the {r['need'] - r['build_need']} spares are not.")
    if st == "low-margin":
        return (f"Low margin: {ad.fmt(r['stock'])} covers the need of {r['need']} with "
                f"{r['stock'] - r['need']} left, under {f} {X} need.")
    if st == "unknown":
        return f"No stock data: {r.get('note') or 'no answer'}."
    return f"In stock: {ad.fmt(r['stock'])} for a need of {r['need']} ({r['ratio']:.0f} {X})."


def shared_sentence(data: ad.Data, s: dict) -> str:
    if s["stock"] is None:
        return "No stock data for the part both boards use."
    return (f"{data.label(s['status'])} for both boards: {ad.fmt(s['stock'])} against a combined need of "
            f"{s['combined_need']} ({s['ratio']:.1f} {X}).")


def need_text(data: ad.Data, r: dict) -> str:
    if r["spares"]:
        return f"{r['build_need']} for {data.boards} boards + {r['spares']} spares = {r['need']}"
    return f"{r['build_need']} for {data.boards} boards, no spares (JLC Basic part)"


def have_text(data: ad.Data, r: dict) -> str:
    if r["stock"] is None:
        why = r.get("note") or "no stock data"
        return f"{why[:1].upper()}{why[1:]}, so no stock to check."
    if r["route"] == "jlc-library":
        return (f"{r['inventory_used']} bought into the JLC library + JLC stock {ad.fmt(r['jlc_stock'])} "
                f"= {ad.fmt(r['stock'])}")
    if r["where"] == "DigiKey":
        return f"DigiKey stock {ad.fmt(r['dk_stock'])} ({r.get('dk_status') or 'no status'}); {r['how']}"
    return f"JLC stock {ad.fmt(r['stock'])} on {data.db}"


def line_brief(data: ad.Data, r: dict) -> str:
    return f"{r['how']}: need {r['need']}, have {ad.fmt(r['stock'])} ({data.label(r['status']).lower()})."


def summary_rows(it: ad.Item) -> list[list[str]]:
    d = it.data
    p = it.primary
    rows = []
    if p is not None:
        rows.append(["Part", f"{p['chosen_mpn']} (LCSC {p['lcsc'] or 'none'}), {p['role']}"])
    if len(it.lines) == 1 or (len(it.boards) == 2 and not it.flagged and it.shared):
        if it.flagged:
            rows += [["Need", need_text(d, p)], ["Have", have_text(d, p)], ["Status", status_sentence(d, p)]]
        else:
            s = it.shared
            per = " + ".join(f"{s['need_' + b]} on the {BOARD[b]}" for b in ad.BOARDS)
            have = f"JLC stock {ad.fmt(s['jlc_stock'])} on {d.db}"
            if s["inventory"]:
                have = f"{s['inventory']} bought into the JLC library + " + have
            alone = ", ".join(f"{BOARD[r['board']]} {r['ratio']:.1f} {X}" for r in it.lines if r["ratio"] is not None)
            rows += [["Need", f"{per} = {s['combined_need']}"], ["Have", have],
                     ["Status", f"In stock for each board alone ({alone}). {shared_sentence(d, s)}"]]
    else:
        same = len({(r["need"], r["stock"], r["status"]) for r in it.lines}) == 1
        if same and p is not None:
            rows += [["Need", need_text(d, p) + " on each board"], ["Have", have_text(d, p)],
                     ["Status", status_sentence(d, p) + " Both boards."]]
        else:
            for r in it.lines:
                rows.append([BOARD[r["board"]], line_brief(d, r)])
        if it.shared_flagged:
            rows.append(["Both boards", shared_sentence(d, it.shared)])
    for r in it.related:
        rows.append([BOARD[r["board"]], f"{r['chosen_mpn']}, " + line_brief(d, r)])
    rows.append(["Fallback", it.text("fallback") if it.needs_fallback_text() else it.fallback()])
    return rows


def chart_bullets(it: ad.Item) -> list[str]:
    d = it.data
    name = chart_name(it)
    extra = [it.text_of(t) for t in it.e.get("chart_note") or []]
    if name.startswith("stock_shared_"):
        s = it.shared
        out = [f"The 2-RX needs {s['need_2rx']} and the 1-RX {s['need_1rx']}: {s['combined_need']} from the one JLC stock.",
               f"Each order buys its own spares, so the combined need counts them twice.",
               shared_sentence(d, s)]
        return out + extra
    r = it.primary
    out = [f"Need {r['need']}: {r['build_need']} placed on {d.boards} boards"
           + (f" plus {r['spares']} spares." if r["spares"] else "."),
           f"Have: {have_text(d, r)}.", status_sentence(d, r)]
    return out + extra


def known_text(it: ad.Item) -> str:
    d = it.data
    parts = [f"{BOARD[r['board']]} {refs_text(r['refs'])}: {line_brief(d, r)}" for r in it.lines + it.related]
    if it.shared and it.shared["stock"] is not None:
        parts.append(f"Both boards: {ad.fmt(it.shared['stock'])} against {it.shared['combined_need']}.")
    parts.append(f"JLC database {d.db}; DigiKey {'live' if d.dk_mode.startswith('live') else 'cache only'}.")
    if it.e.get("known"):
        parts.append(it.text("known"))
    return " ".join(parts)


def followup_fields(it: ad.Item) -> list[list[str]]:
    p = it.primary
    issue = it.text("issue") if it.e.get("issue") else (
        status_sentence(it.data, p) if p in it.flagged else shared_sentence(it.data, it.shared))
    return [["Issue", issue], ["Why it matters", it.text("why")], ["What is known", known_text(it)],
            ["Ways to close it", it.text("ways")], ["Where it closes", it.text("closes")],
            ["Decision needed", it.text("decision")]]


def item_sources(it: ad.Item) -> str:
    return "; ".join([it.data.sources()] + [str(s) for s in it.e.get("sources") or []])


# ------------------------------------------------------------------------------ table rows
def closest_rows(data: ad.Data) -> list[list[str]]:
    ok = sorted([r for r in data.lines if r["status"] == "ok" and r["ratio"] is not None], key=lambda r: r["ratio"])
    return [[BOARD[r["board"]], refs_text(r["refs"]), r["chosen_mpn"], r["how"], str(r["need"]), ad.fmt(r["stock"]),
             f"{r['ratio']:.0f} {X}"] for r in ok[:ad.CLOSEST]]


def shared_rows(data: ad.Data, every: bool = False) -> list[list[str]]:
    sel = [s for s in data.shared
           if every or s["status"] in ad.FLAG_SHARED or (s["ratio"] is not None and s["ratio"] < ad.SHARED_LIST_BELOW)]
    sel.sort(key=lambda s: (s["ratio"] is None, s["ratio"] or 0, s["mpn"]))
    return [[s["mpn"], f"2-RX {refs_text(s['refs_2rx'])} / 1-RX {refs_text(s['refs_1rx'])}",
             f"{s['need_2rx']} + {s['need_1rx']} = {s['combined_need']}", ad.fmt(s["stock"]),
             "-" if s["ratio"] is None else f"{s['ratio']:.1f} {X}", data.label(s["status"])] for s in sel]


def outside_rows(data: ad.Data) -> list[list[str]]:
    order = list(ad.BOUGHT.values())
    sel = [r for r in data.lines if r["route"] not in ("jlc-stock", "")]
    sel.sort(key=lambda r: (order.index(r["how"]), ad.BOARDS.index(r["board"]), r["refs"]))
    return [[BOARD[r["board"]], refs_text(r["refs"]), r["chosen_mpn"], r["how"], str(r["need"]), ad.fmt(r["stock"]),
             r["where"], data.label(r["status"])] for r in sel]


def change_label(data: ad.Data, code: str) -> str:
    return data.label(code) if code else "-"


def change_part(data: ad.Data, c: dict) -> str:
    r = data.line(c["board"], c["refs"]) or data.prev_lines.get((c["board"], c["refs"]))
    return r["chosen_mpn"] if r else ""


def change_rows(data: ad.Data, every: bool = False) -> tuple[list[list[str]], int]:
    """Rows of the changes slide (status changes, new or removed lines, and stock moves while under
    100 x need; every change with `every`) and the count of the other moves."""
    rows, other = [], 0
    for c in data.changes:
        shown = every or c["change"] != "changed" or c["old_status"] != c["new_status"] or c.get("under_100x") == "yes"
        if not shown:
            other += 1
            continue
        rows.append([BOARD[c["board"]], refs_text(c["refs"]), change_part(data, c),
                     ad.fmt(ad._int(c["old_stock"])), ad.fmt(ad._int(c["new_stock"])), str(c["need"]),
                     change_label(data, c["old_status"]), change_label(data, c["new_status"])])
    return rows, other


def appendix_rows(data: ad.Data, board: str) -> list[list[str]]:
    rs = sorted([r for r in data.all_lines if r["board"] == board],
                key=lambda r: (ad.ORDER.index(r["status"]), r["refs"]))
    return [[refs_text(r["refs"]), r["chosen_mpn"], r["how"], str(r["need"]) if r["route"] else "-",
             ad.fmt(r["stock"]) if r["route"] else "-", data.label(r["status"])] for r in rs]


# ------------------------------------------------------------------------------ slides
def title_slide(data: ad.Data) -> dict:
    return {"layout": "title", "title": "Parts availability for the FMCW3 radar boards (Rev A)",
            "subtitle": f"Snapshot {data.name}: stock against what {data.boards} boards of each type need, both boards",
            "subtitle_pt": 22}


def glance_slide(data: ad.Data, items: list[ad.Item]) -> dict:
    n = {b: sum(r["board"] == b for r in data.lines) for b in ad.BOARDS}
    cannot = [r for r in data.lines if r["status"] == "cannot-build"]
    first = (f"Nothing stops a {data.boards}-board build of either board today." if not cannot else
             f"{len(cannot)} line{'s' if len(cannot) > 1 else ''} stop{'' if len(cannot) > 1 else 's'} "
             f"a {data.boards}-board build: " + ", ".join(f"{BOARD[r['board']]} {refs_text(r['refs'])}" for r in cannot) + ".")
    k = len(items)
    caption = f"{first} {k} item{'s' if k != 1 else ''} need{'' if k != 1 else 's'} a decision."
    return {"layout": "glance", "title": f"At a glance: snapshot {data.name}",
            "facts": [["Snapshot", data.name], ["JLC stock", data.db_text()], ["DigiKey stock", data.dk_text()],
                      ["Boards", f"{data.boards} of each type"],
                      ["Spares", f"{data.spares} per line, except JLC Basic parts"],
                      ["Lines checked", f"{n['2rx']} on the 2-RX, {n['1rx']} on the 1-RX"]],
            "figure": "how_bought.png",
            "boards": [{"name": f"{BOARD[b]} board", "counts": [list(c) for c in data.counts(b)]} for b in ad.BOARDS],
            "caption": caption, "sources": data.sources()}


def method_slide(data: ad.Data) -> dict:
    b, s, f = data.boards, data.spares, factor()
    return {"layout": "method", "title": "How each line is checked",
            "steps": [
                {"head": "1. Need", "lines": [f"Parts per board {X} {b} boards", f"+ {s} spares (not for JLC Basic parts)",
                                              f"Example: 1 mixer per board → {b} + {s} = {b + s}"]},
                {"head": "2. What can be had", "lines": [
                    "JLC stock: JLC's own stock",
                    "JLC stock (pre-bought): parts bought into the JLC library first, then JLC stock",
                    "JLC global sourcing, DigiKey hand-solder: DigiKey stock"]},
                {"head": "3. Status", "lines": [
                    "Compare the two (next row)",
                    "A part on both boards from JLC stock is checked again against both needs together",
                    "JLC database is daily: check red, orange and amber lines on the JLC page"]}],
            "rules": [[data.label("cannot-build"), f"have less than the {b} boards need",
                       "Change the part or source it elsewhere before the order"],
                      ["No spare", f"enough for {b} boards, not for the {s} spares", "Accept, or buy spares"],
                      ["Low margin", f"covers the need, but less than {f} {X} need on hand",
                       "Check on the JLC page before ordering"],
                      ["No stock data", "part not named yet, or no answer", "Name the part; rerun"],
                      ["In stock", f"{f} {X} need or more", "Nothing"]],
            "sources": "parts/availability_report.py (par-14); need and status rules as in the par-14 directive"}


def also_rows(data: ad.Data) -> list[str]:
    changed = (f"What changed since the previous snapshot ({data.prev_name})" if data.prev_name
               else "What changed: first snapshot, nothing to compare yet")
    return ["Stock margin of every line, both boards", "Closest calls: in stock, but with the least to spare",
            "Both boards drawing on the same JLC stock",
            "Parts bought outside JLC stock: pre-bought, JLC global sourcing, hand-solder", changed,
            "How to reproduce: rerun the check", "Appendix: every line on each board"]


def outline_slides(data: ad.Data, items: list[ad.Item]) -> list[dict]:
    rows = [{"n": it.n, "title": it.text("title"), "why": it.text("outline"), "boards": it.boards_chip(),
             "bought": it.bought_chips(), "status": data.label(it.status), "action": it.text("action")}
            for it in items]
    pages = [rows[i:i + OUTLINE_ROWS] for i in range(0, len(rows), OUTLINE_ROWS)] or [[]]
    out = []
    for i, pg in enumerate(pages):
        t = "Outline: lines that need a decision" + (f" ({i + 1} of {len(pages)})" if len(pages) > 1 else "")
        sl = {"layout": "outline_status", "title": t, "rows": pg}
        if i == len(pages) - 1:
            sl["also"] = {"heading": "Also in this report", "rows": also_rows(data)}
        sl["sources"] = data.sources()
        out.append(sl)
    return out


def margin_slide(data: ad.Data) -> dict:
    with_data = [r for r in data.lines if r["ratio"] is not None]
    n_ok = sum(r["status"] == "ok" for r in with_data)
    return {"layout": "figure", "title": "Stock margin of every line", "figure": "margin_all.png", "bullets": [
        f"Each bar is one line: what can be had divided by what {data.boards} boards and spares need. "
        f"Above the dashed line is {factor()} {X} need.",
        f"{n_ok} of the {len(with_data)} lines with stock data are in stock; the bars at the left are the lines "
        f"in this report."], "sources": data.sources()}


def item_slides(it: ad.Item) -> list[dict]:
    n, e = it.n, it.e
    src = item_sources(it)
    out = [{"layout": "summary", "title": f"{n}. {it.text('title')}: {it.status_phrase()}", "rows": summary_rows(it),
            "figure": map_name(it), "caption": it.text("map_note") or f"{BOARD[it.boards[0]]} board.",
            "sources": src}]
    ch = chart_name(it)
    if ch.startswith("sch_"):
        sc = e["schematic"]
        out.append({"layout": "figure", "title": f"{n}. {e['name']}: schematic", "figure": ch,
                    "caption": str(sc.get("note", "")), "sources": src})
    elif ch:
        what = "both boards against one stock" if ch.startswith("stock_shared_") else "need against stock"
        out.append({"layout": "figure_bullets", "title": f"{n}. {e['name']}: {what}", "figure": ch,
                    "bullets": chart_bullets(it), "fig_w": 7.2, "sources": src})
    out.append({"layout": "followup", "title": f"{n}. {e['name']}: follow-up, {it.text('followup_title')}",
                "fields": followup_fields(it), "sources": src})
    return out


def table_slides(data: ad.Data) -> list[dict]:
    src = data.sources()
    f = factor()
    out = [{"layout": "table", "title": "Closest calls: in stock, with the least to spare",
            "head": ["Board", "Refs", "Part", "How it is bought", "Need", "Stock", "Stock / need"],
            "rows": closest_rows(data), "widths": [0.8, 1.8, 3.0, 3.0, 0.8, 1.2, 1.5], "size": 11,
            "note": f"The {ad.CLOSEST} lowest stock-to-need ratios among lines that are in stock. All have at least "
                    f"{f} {X} need; these are the ones to look at first on the JLC page before ordering.",
            "sources": src}]
    sh = shared_rows(data)
    note = (f"The check per board looks at each board alone. Parts on both boards that come from JLC stock share it "
            f"({len(data.shared)} parts): listed are those under {ad.SHARED_LIST_BELOW} {X} the combined need, or low "
            f"margin or worse. Both orders draw on the same stock; every part is in the PDF appendix.")
    if sh:
        out.append({"layout": "table", "title": "Both boards draw on the same JLC stock",
                    "head": ["Part", "Where", "Need, both boards", "JLC stock + bought", "Stock / need",
                             "Status, both boards"],
                    "rows": sh, "widths": [2.6, 3.3, 2.0, 1.3, 1.4, 2.0], "size": 12, "fill": {5: STATUS_FILL},
                    "note": note, "sources": src + f"; check across boards {data.shared_source}"})
    else:
        out.append({"layout": "bullet", "title": "Both boards draw on the same JLC stock",
                    "bullets": [f"No part on both boards is under {ad.SHARED_LIST_BELOW} {X} the combined need.", note],
                    "sources": src})
    out.append({"layout": "table", "title": "Parts bought outside JLC stock",
                "head": ["Board", "Refs", "Part", "How it is bought", "Need", "Have", "From", "Status"],
                "rows": outside_rows(data), "widths": [0.75, 1.45, 2.2, 2.7, 0.65, 0.85, 1.75, 1.75], "size": 11,
                "fill": {3: HOW_FILL, 7: STATUS_FILL},
                "note": "Pre-bought: parts bought ahead into the JLC library. JLC global sourcing and hand-solder lines "
                        "are checked against DigiKey stock.", "sources": src + "; parts/inventory.csv"})
    if not data.prev_name:
        out.append({"layout": "bullet", "title": "What changed since the previous snapshot", "bullets": [
            "First snapshot: nothing to compare yet.",
            "The next run of parts/availability_report.py compares its snapshot with this one."], "sources": src})
    else:
        rows, other = change_rows(data)
        p, s = data.prev_name, data.name
        tail = (f" {other} more line{'s' if other != 1 else ''} moved by 20 % or more, all with over 100 {X} need; "
                f"every change is in the PDF appendix." if other else "")
        if rows:
            out.append({"layout": "table", "title": f"What changed since {p}",
                        "head": ["Board", "Refs", "Part", f"Stock {p}", f"Stock {s}", "Need", f"Status {p}",
                                 f"Status {s}"],
                        "rows": rows, "widths": [0.8, 1.3, 2.6, 1.5, 1.5, 0.8, 2.0, 2.0], "size": 12,
                        "fill": {6: STATUS_FILL, 7: STATUS_FILL},
                        "note": f"Lines whose status changed, new or removed lines, and lines whose stock moved by "
                                f"20 % or more while under 100 {X} need.{tail}",
                        "sources": src + f"; previous snapshot parts/out/availability/{p}/lines.csv; {data.changes_source}"})
        else:
            out.append({"layout": "bullet", "title": f"What changed since {p}", "bullets": [
                "No line changed status, and no line under 100 " + X + " need moved by 20 % or more." + tail],
                "sources": src})
    return out


def rerun_slide() -> dict:
    return {"layout": "steps", "title": "How to reproduce: rerun the check", "steps": [
        {"n": 1, "head": "Take a new snapshot", "cmd": "./run parts/availability_report.py --refresh",
         "why": "Downloads today's JLC database and asks DigiKey; writes parts/out/availability/<date>/ and never "
                "overwrites one."},
        {"n": 2, "head": "Rebuild this report", "cmd": "./run tools/build_report.py analysis/14_parts_availability",
         "why": "Builds from the latest snapshot and compares it with the one before. It stops when a flagged line "
                "has no entry in actions.yaml. No circuit simulation and no GUI model here; the runbook is "
                "analysis/14_parts_availability/README.md."},
        {"n": 3, "head": "Check the flagged lines by hand", "cmd": "JLC and DigiKey part pages",
         "why": "The JLC database is daily and has no pre-order status; check every red, orange and amber line on the "
                "JLC page."}],
        "sources": "analysis/14_parts_availability/README.md; MANUAL.md (parts availability); parts/README.md; "
                   "analysis/14_parts_availability/actions.yaml"}


def appendix_slides(data: ad.Data) -> list[dict]:
    return [{"layout": "table", "title": f"Appendix: every line on the {BOARD[b]}",
             "head": ["Refs", "Part", "How it is bought", "Need", "Have", "Status"], "rows": appendix_rows(data, b),
             "widths": [3.3, 3.4, 2.2, 0.8, 1.3, 1.6], "size": 9.5, "max_h": 5.1, "fill": {5: STATUS_FILL},
             "sources": data.sources()} for b in ad.BOARDS]


def slides(data: ad.Data, items: list[ad.Item]) -> list[dict]:
    out = [title_slide(data), glance_slide(data, items), method_slide(data)]
    out += outline_slides(data, items)
    out.append(margin_slide(data))
    for it in items:
        out += item_slides(it)
    out += table_slides(data)
    out.append(rerun_slide())
    out += appendix_slides(data)
    return out


def render(data: ad.Data, items: list[ad.Item]) -> str:
    head = ("# Written by deck_gen.py (called from figures.py) from the latest parts-availability snapshot and "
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
