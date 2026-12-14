"""par-13 step 7: the report text of the final parts report (writeup.md), made from the records.

figures.py calls `write` after the deck, so the report cannot drift from decisions.yaml, the figures
and parts/final_parts.csv. It adds these keys to build/facts.json, which writeup.md names with
{{fact:KEY}}:

    t_outline        the outline: items 1-18 with boards, board change, how it is bought, reason
    items_md         items 1-18 in outline order, each as the deck has it (summary and board map,
                     schematic, options and analysis, follow-ups) with the full reasoning of its
                     rows of parts/final_parts.csv (reason, evidence with pages, analysis, fallback)
    t_final_2rx, t_final_1rx   appendix: parts/final_parts.csv per board
    t_decisions      appendix: every decision, dated
    t_followups      appendix: every follow-up
    n_items, n_followups, n_decisions

Every number is typed in decisions.yaml next to its source or read from a file on record; this
module only lays them out. Run `python writeup_gen.py` to refresh the keys alone.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = HERE / "build"
sys.path[:0] = [str(HERE), str(ROOT / "parts"), str(ROOT / "tools")]
import final_parts as fp  # noqa: E402
import tables as tb  # noqa: E402
import route_data as rd  # noqa: E402

BOARD = {"2rx": "2-RX", "1rx": "1-RX"}
# characters pdflatex cannot print, written the way a datasheet would in plain text
SPECIAL = {"→": "->", "←": "<-", "×": "x", "–": "-", "—": "-", "−": "-", "≈": "~", "≥": ">=", "≤": "<=",
           "µ": "u", "μ": "u", "Ω": "ohm", "°": " deg", "±": "+/-", "‑": "-", "’": "'", "‘": "'",
           "“": '"', "”": '"', "…": "...", "·": ".", "½": "1/2", "Δ": "delta", "√": "sqrt", "≠": "!=",
           "✓": "yes", "✗": "no"}


def die(msg: str):
    raise SystemExit(f"error: writeup_gen.py: {msg}")


def clean(s) -> str:
    s = str(s if s is not None else "")
    for k, v in SPECIAL.items():
        s = s.replace(k, v)
    return " ".join(s.split())


def esc(s) -> str:
    return tb.esc(clean(s))


def chip(v) -> str:
    if isinstance(v, dict):
        if "2rx" in v:  # the report is the 2-RX record (par-22)
            return str(v["2rx"])
        return "; ".join(f"{BOARD[k]}: {x}" for k, x in v.items())
    return str(v)


def code_list(sources) -> str:
    out = []
    for s in sources or []:
        s = clean(s).replace("`", "'")
        if s not in out:
            out.append(s)
    return "; ".join(f"`{s}`" for s in out)


def src_line(sources) -> str:
    c = code_list(sources)
    return f"*Sources:* {c}\n" if c else ""


def rel(name: str) -> str:
    """Path of a figure from the report folder (a name made by figures.py, or a snapshotted data/ png)."""
    if "/" in name:
        prefix = "parts/reports/decisions/"
        if name.startswith(prefix):
            p = name[len(prefix):]
        elif name.startswith("data/"):
            p = name
        else:
            die(f"figure {name}: expected parts/reports/decisions/data/... or data/...")
    else:
        p = f"build/{name}.png" if not name.endswith(".png") else f"build/{name}"
    if not (HERE / p).is_file():
        die(f"figure {p} not found (figures.py draws it before this runs)")
    return p


def image(name: str, caption: str, pct: int = 90) -> str:
    return f"![{esc(caption)}]({rel(name)}){{width={pct}%}}\n"


def pct_of(width) -> int:
    return 90 if not width else max(40, min(90, round(float(width) / 12.1 * 100)))


def para(text) -> str:
    return esc(text) + "\n"


def bullets(items) -> str:
    return "\n".join(f"- {esc(b)}" for b in items) + "\n"


def small(md: str) -> str:
    """A table in footnote size (raw LaTeX, dropped by other writers)."""
    return "\\begingroup\\footnotesize\n\n" + md + "\n\n\\endgroup\n"


def labelled(rows) -> str:
    """Labelled rows as a two-column table: label, text."""
    return "\n".join(f"- **{esc(a)}:** {esc(b)}" for a, b in rows) + "\n"


def table_csv(path: Path, note: str | None, sources) -> str:
    with path.open(newline="") as fh:
        rows = list(csv.reader(fh))
    md = small(tb.md_table(rows[0], rows[1:]))
    return md + (para(note) if note else "") + "\n" + src_line(sources)


# ------------------------------------------------------------------------------ full record
def matching_rows(rows: list[dict], it: dict) -> list[dict]:
    out = []
    for r in rows:
        want = set((it.get("refs") or {}).get(r["board"], []))
        if want & set(fp.split_refs(r["refs"])):
            out.append(r)
    return out


def full_record(rows: list[dict], it: dict) -> str:
    sel = matching_rows(rows, it)
    if any(r["board"] == "2rx" for r in sel):  # the 2-RX record; a shelved item has only 1-RX rows
        sel = [r for r in sel if r["board"] == "2rx"]
    if not sel:
        return "No row of `parts/final_parts.csv` names the refs of this item.\n"
    groups: dict[tuple, list[dict]] = {}
    for r in sel:
        k = (r["role"], r["original_mpn"], r["chosen_mpn"], r["lcsc"], r["route"], r["change"], r["fitted"])
        groups.setdefault(k, []).append(r)
    out = []
    for rs in groups.values():
        g = "rx1rx2" if all(r["board"] == "1rx" and r["fitted"] == "no" and r["change"] != "none" for r in rs) else "x"
        out.append(tb.entry_md(rs, g))
    return "\n".join(out)


# ------------------------------------------------------------------------------ one item
def board_figures(name: str, variants: dict, caption: str, pct: int = 90) -> str:
    # the report is the 2-RX record (par-22): the 1-RX variant of a figure is not drawn here
    return image(name, f"{caption} 2-RX board." if name in variants else caption, pct)


def route_cell(it: dict, rt: rd.Routes) -> str:
    """The sourcing route of an item from parts/out/routes.csv: its 2-RX lines' routes, 'Not bought' when shelved."""
    if it.get("shelved"):
        return f"{rd.SHELVED_CHIP} (shelved)"
    return " / ".join(rt.chips([str(r) for r in (it.get("refs") or {}).get("2rx", [])]))


def item_md(it: dict, variants: dict, rows: list[dict], rstatus: dict | None = None, rt: rd.Routes | None = None) -> str:
    n = it["id"]
    rt = rt or rd.load()
    out = [f"## {n}. {esc(it['title'])}{' (shelved)' if it.get('shelved') else ''}\n"]
    if it.get("shelved"):
        out.append(f"*Shelved {esc(str(it['shelved']))}: the 1-RX is on hold (the user). This section stays as the record; "
                   "nothing is bought for it.*\n")
    out.append(f"**Why.** {esc(it['reason'])}.\n")
    status = f"{it['status']}"
    if it.get("decided"):
        status += "; " + "; ".join(it["decided"])
    route_line = "" if it.get("shelved") else (
        f" **Route, {rt.db}:** {esc(route_cell(it, rt))}. {esc(rd.item_text(rt, it))}")
    out.append(f"**Boards:** {esc(it['boards'])}. **Board change:** {esc(chip(it['board_change']))}. "
               f"**How it is bought (record):** {esc(chip(it['route']))}.{route_line} **Status:** {esc(status)}.\n")
    if it.get("awaiting_review"):
        rs = rstatus or {}
        names = ", ".join(f"{n} ({rs[n]})" if n in rs else n for n in it["awaiting_review"])
        out.append(f"**Not accepted yet:** {esc(names)}. What it adds in this section (its stock numbers "
                   "and results) is not accepted yet.\n")
    sm = it["summary"]
    out.append("### Summary and where it is on the board\n")
    if "rows" in sm:
        out.append(labelled(sm["rows"]))
        bm = sm["board_map"]
        out.append(board_figures(bm["figure"], variants, bm["note"]))
    else:
        out.append(bullets(sm["bullets"]))
        if sm.get("figure"):
            out.append(image(sm["figure"], it.get("slide_title") or it["title"], pct_of(sm.get("width"))))
    out.append(src_line(sm.get("sources")))
    out.append("### Schematic\n")
    sc = it.get("schematic")
    if sc:
        names = sc.get("figures") or [sc["figure"]]
        for f in names:
            out.append(board_figures(f, variants, sc["note"]) if len(names) == 1 else image(f, sc["note"]))
        if len(names) > 1:
            out.append(para(sc["note"]))
        out.append(src_line(sc.get("sources")))
    else:
        out.append(para(f"None. {it.get('no_schematic', '')}"))
    n_t = 0
    for s in it.get("slides") or []:
        title = s["title"]
        out.append(f"### {esc(title)}\n")
        if s["type"] == "table":
            n_t += 1
            out.append(table_csv(BUILD / "tables" / f"{it['key']}_{n_t}.csv", s.get("note"), s.get("sources")))
            continue
        out.append(image(s["figure"], s.get("note") if not s.get("bullets") and s.get("note") else title,
                         pct_of(s.get("width") or s.get("fig_w"))))
        if s.get("bullets"):
            out.append(bullets(s["bullets"]))
        out.append(src_line(s.get("sources")))
    out.append("### The record behind it (`parts/final_parts.csv`)\n")
    out.append("Full reasoning, evidence (manifest id and page), analysis and fallback of each row this item "
               "covers, from the record the deck abbreviates.\n")
    out.append(full_record(rows, it))
    fus = it.get("followups") or []
    out.append("### Open follow-ups\n")
    if not fus:
        out.append("None open for this item.\n")
    for fu in fus:
        out.append(f"#### {esc(fu['outline'])}\n")
        fields = [("Issue", fu["issue"])]
        if fu.get("why"):
            fields.append(("Why it matters", fu["why"]))
        fields.append(("What is known", fu["known"]))
        fields += [tuple(x) for x in fu.get("extra") or []]
        if fu.get("ways"):
            fields.append(("Ways to close it", fu["ways"]))
        fields += [("Where it closes", fu["closes"]), ("Decision needed", fu["decision"])]
        out.append(labelled(fields))
        if fu.get("figure"):
            out.append(image(fu["figure"], fu["slide_title"], pct_of(fu.get("fig_w"))))
        out.append(src_line(fu.get("sources")))
    out.append(f"*Records for the whole item:* {code_list(it.get('sources'))}\n")
    return "\n".join(x for x in out if x)


def shift_headings(md: str) -> str:
    """One level deeper (an item section moved under an appendix heading)."""
    return "\n".join("#" + ln if ln.startswith("#") else ln for ln in md.split("\n"))


# ------------------------------------------------------------------------------ tables
def decisions_table(items: list[dict]) -> tuple[str, int]:
    rows = []
    for it in items:
        for d in it.get("decided") or []:
            date, _, text = d.partition(" ")
            rows.append([date, it["id"], it["title"], text])
    rows.sort(key=lambda r: (r[0], r[1]))
    return tb.md_table(["Date", "Item", "Decision", "Directive and note"], rows), len(rows)


def followups_table(items: list[dict]) -> tuple[str, int]:
    rows = [[it["id"], fu["outline"], fu["issue"], fu["closes"], fu["decision"]]
            for it in items for fu in it.get("followups") or []]
    return tb.md_table(["Item", "Follow-up", "Issue", "Where it closes", "Decision needed"], rows), len(rows)


def sourcing_route(r: dict, rt: rd.Routes) -> str:
    """The sourcing route of a record row (2-RX: from parts/out/routes.csv; the shelved 1-RX has none)."""
    if r["board"] != "2rx":
        return "shelved"
    got = rt.routes_of(fp.split_refs(r["refs"]))
    return " / ".join(rd.LABEL[k] for k in got) or "-"


def final_table(rows: list[dict], board: str, rt: rd.Routes) -> str:
    sel = [r for r in rows if r["board"] == board]
    return small(tb.md_table(
        ["Refs", "Role", "Original", "Chosen", "LCSC", "Route (record)", "Route " + rt.db, "Change", "Fitted", "Status"],
        [[", ".join(fp.split_refs(r["refs"])), r["role"], r["original_mpn"], r["chosen_mpn"], r["lcsc"],
          r["route"] or "-", sourcing_route(r, rt) if r["fitted"] == "yes" and r["route"] else "-", r["change"],
          r["fitted"], r["status"]] for r in sel]))


def sourcing_table(dec: dict) -> str:
    rows = [[str(d["date"]), d["title"], d["decision"], d["why"], d["fallback"],
             ", ".join(str(i) for i in d.get("items") or []) or "-"] for d in dec["sourcing"]]
    return tb.md_table(["Date", "Decision", "What", "Why", "Fallback", "Items"], rows)


def changes_table(dec: dict, rt: rd.Routes) -> tuple[str, int]:
    """The changes to the existing 2-RX board, in the slide order of the deck (par-22 step 4), from `review`."""
    import deck_gen as dg  # the same text as the slides: route line, refs, order
    order = dec["review"]["order"]
    rows = [[f"Change {k}", dec["review"]["changes"][c]["bottom"], dec["review"]["changes"][c]["pill"],
             dec["review"]["changes"][c]["upstream"], dec["review"]["changes"][c]["now"],
             dec["review"]["changes"][c]["why"], dec["review"]["changes"][c]["fallback"],
             dg.route_line(rt, dg.refs_of(dec, c))] for k, c in enumerate(order, 1)]
    return small(tb.md_table(["No", "Change", "Status", "Upstream", "Now", "Why", "Fallback", "Sourcing"], rows)), len(rows)


def counts_table(rt: rd.Routes) -> str:
    c = rt.counts()
    rows = [[rd.LABEL[k], c[k]["lines"], c[k]["to_buy"], c[k]["units"], f"{c[k]['usd']:,.2f}"] for k in rd.ROUTES]
    rows.append(["All", sum(x["lines"] for x in c.values()), sum(x["to_buy"] for x in c.values()),
                 sum(x["units"] for x in c.values()), f"{sum(x['usd'] for x in c.values()):,.2f}"])
    return tb.md_table(["Route", "Lines", "Lines to buy", "Units to buy", "USD"], rows)


def buy_now_table(rt: rd.Routes) -> str:
    rows = [[p["refs"].replace(";", ", "), p["mpn"], p["buy_qty"], rd.LABEL[p["route"]],
             f"{p['jlc_db_stock']} / {p['dk_stock'] if p['dk_stock'] != '' else 'no answer'}", p["unit_price"],
             p["ext_price"]] for p in rt.buy_now()]
    return tb.md_table(["Refs", "Part", "To buy", "Route", "Stock JLC / DigiKey", "Unit USD", "Ext USD"], rows)


# ------------------------------------------------------------------------------ entry
def facts_for(dec: dict, manifest: dict) -> dict:
    rows = fp.load_parts()
    items = dec["items"]
    rt = rd.load()
    variants = manifest.get("variants_1rx") or {}
    shelved = [it for it in items if it.get("shelved")]
    ctab, nch = changes_table(dec, rt)
    # the report is the 2-RX record: the shelved 1-RX items are laid out in appendix A2 only (par-22)
    items = [it for it in items if not it.get("shelved")]
    dtab, nd = decisions_table(items)
    ftab, nf = followups_table(items)
    shelved_md = "\n".join(shift_headings(item_md(it, variants, rows, dec.get("review_status"), rt)) for it in shelved)
    return {
        "t_changes": ctab, "n_changes": nch,
        "n_items": len(items), "n_decisions": nd, "n_followups": nf, "as_of": str(dec["as_of"]),
        "t_outline": tb.md_table(["No", "Decision", "Boards", "Board change", "How it is bought (record)",
                                  "Route " + rt.db, "Why"],
                                 [[it["id"], it["title"] + (" (shelved)" if it.get("shelved") else ""), it["boards"],
                                   chip(it["board_change"]), chip(it["route"]), route_cell(it, rt), it["reason"]]
                                  for it in items]),
        "items_md": "\n".join(item_md(it, variants, rows, dec.get("review_status"), rt) for it in items),
        "pending_items": ", ".join(f"item {it['id']} ({it['title'].split(' (')[0].split(':')[0]})"
                                   for it in items if it.get("status") == "pending review") or "none",
        "pending_items_n": sum(it.get("status") == "pending review" for it in items),
        "not_accepted": ", ".join(f"{n} ({s})" for n, s in (dec.get("review_status") or {}).items()) or "none",
        "t_final_2rx": final_table(rows, "2rx", rt), "t_final_1rx": final_table(rows, "1rx", rt),
        "items_1rx_md": shelved_md, "ids_main": ", ".join(str(it["id"]) for it in items),
        "t_decisions": dtab, "t_followups": ftab,
        "t_sourcing_decisions": sourcing_table(dec), "t_routes": counts_table(rt), "t_buy_now": buy_now_table(rt),
        "route_title": rt.stamp(), "route_stamp": esc(rt.stamp()),
        "shelved_items": ", ".join(str(it["id"]) for it in shelved), "n_shelved": len(shelved),
    }


def write(dec: dict, manifest: dict) -> int:
    f = BUILD / "facts.json"
    facts = json.loads(f.read_text()) if f.is_file() else {}
    new = facts_for(dec, manifest)
    facts.update(new)
    f.write_text(json.dumps(facts, indent=1))
    return len(new["items_md"].splitlines())


def main() -> None:
    dec = yaml.safe_load((HERE / "decisions.yaml").read_text())
    mf = BUILD / "figures.json"
    manifest = json.loads(mf.read_text()) if mf.is_file() else {}
    print(f"writeup facts: items_md {write(dec, manifest)} lines")


if __name__ == "__main__":
    main()
