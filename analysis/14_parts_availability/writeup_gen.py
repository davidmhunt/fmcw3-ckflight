"""par-14, reworked by par-21 step 5: the report text of the sourcing report (writeup.md), from the
same routes, purchase list, actions.yaml and text builders (deck_gen.py) as the deck.

figures.py calls `write` after the deck. It writes build/facts.json, whose keys writeup.md names
with {{fact:KEY}}:

    snapshot, previous, boards, n_lines, n_items, db, dk_window, check_window, stamp, sources
                                        the check in words
    t_counts, caption_answer            the answer: lines, lines to buy, units and USD per route
    t_buy_now, jlc_rest                 the buy-now part of the purchase list; the rest of it in a line
    t_closest, t_global, t_replace, t_direct   one table per route
    t_risk                              the at-risk lines
    items_md                            one subsection per actions.yaml entry: board map and follow-up
    changes_md                          what changed since the previous check
    decisions_md                        the open decisions
    a_lines, a_purchase, a_changes, a_provenance   appendix: every line, the whole purchase list, every
                                        change, the provenance of the check
Run `python writeup_gen.py` to refresh the keys alone.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
sys.path.insert(0, str(HERE))
import avail_data as ad  # noqa: E402

dg = ad.local("deck_gen")

# characters pdflatex cannot print, written as plain text
SPECIAL = {"×": "x", "→": "->", "—": "-", "–": "-", "−": "-", "’": "'", "‘": "'",
           "“": '"', "”": '"', "µ": "u", "≤": "<=", "≥": ">=", "°": " deg"}


def clean(s) -> str:
    s = str("" if s is None else s)
    for k, v in SPECIAL.items():
        s = s.replace(k, v)
    s = s.encode("ascii", "replace").decode().replace("?", "-") if not s.isascii() else s
    return " ".join(s.split())


def esc(s) -> str:
    return re.sub(r"([\\*_$<>\[\]~^|#@`])", r"\\\1", clean(s))


def md_table(header, rows) -> str:
    """A pipe table whose separator is long enough that pandoc wraps the cells."""
    cells = [[esc(c) for c in r] for r in rows]
    n = len(header)
    w = [min(max([7, len(str(header[i]))] + [len(r[i]) for r in cells]), 30) + 3 for i in range(n)]
    scale = max(1.0, 130 / sum(w))
    out = ["| " + " | ".join(esc(h) for h in header) + " |", "|" + "|".join("-" * max(3, round(x * scale)) for x in w) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in cells]
    return "\n".join(out)


def small(md: str) -> str:
    return "\\begingroup\\footnotesize\n\n" + md + "\n\n\\endgroup\n"


def labelled(rows) -> str:
    return "\n".join(f"- **{esc(a)}:** {esc(b)}" for a, b in rows) + "\n"


def image(name: str, caption: str, pct: int = 90) -> str:
    if not (BUILD / name).is_file():
        raise SystemExit(f"error: writeup_gen.py: figure build/{name} not found (figures.py draws it first)")
    return f"![{esc(caption)}](build/{name}){{width={pct}%}}\n"


def src_line(text) -> str:
    items = text if isinstance(text, list) else [text]
    return f"*Sources:* {esc('; '.join(str(x) for x in items))}\n"


# ------------------------------------------------------------------------------ sections
def item_md(it: ad.Item) -> str:
    marks = "; ".join(it.marks())
    out = [f"## {it.n}. {esc(it.text('title'))}\n",
           f"**Refs:** {esc(ad.refs_text(it.e['refs']))}. **Route:** {esc(it.line['route_label'])}. "
           f"**Marks:** {esc(marks or 'none')}.\n",
           image(dg.map_name(it), it.text("map_note") or "2-RX board.", 60),
           f"### Follow-up: {esc(it.text('followup_title'))}\n", labelled(dg.followup_fields(it)),
           src_line(dg.item_sources(it))]
    return "\n".join(out)


def appendix_lines(data: ad.Data) -> str:
    rs = sorted(data.lines, key=lambda r: (ad.ROUTES.index(r["route"]), r["at_risk"] == "", r["refs"]))
    rows = [[ad.refs_text(r["refs"]), r["mpn"], r["route_label"], str(r["need"]), str(r["spares"]), str(r["buy_qty"]),
             str(r["held"] or "-"), ad.fmt(r["jlc_stock"]), ad.dk_text(r), r["lifecycle"] or "-",
             "-" if r["lead_weeks"] is None else str(r["lead_weeks"]), r["at_risk"] or "-"] for r in rs]
    return small(md_table(["Refs", "Part", "Route", "Need", "Spares", "Buy qty", "Held", "JLC stock", "DigiKey stock",
                           "Lifecycle", "Lead wk", "Risk"], rows))


def appendix_purchase(data: ad.Data) -> str:
    rows = [[ad.refs_text(p["refs"]), p["mpn"] + (f" ({p['lcsc']})" if p["lcsc"] else ""), p["need"], p["spares"],
             p["held"] or "-", p["buy_qty"], p["route"], p["jlc_db_stock"], p["dk_stock"] if p["dk_stock"] != "" else ("not listed" if p["dk_checked"] else "not asked"),
             p["unit_price"] or "-", p["ext_price"] or "-", p["buy_now"] or "-", p["at_risk"] or "-"] for p in data.purchase]
    tot = ad.sr.totals(data.purchase)
    rows.append(["Total", f"{sum(v['lines'] for v in tot.values())} lines", "", "", "",
                 sum(v["units"] for v in tot.values()), "", "", "", "", f"{sum(v['price'] for v in tot.values()):.2f}", "", ""])
    return small(md_table(["Refs", "Part", "Need", "Spares", "Held", "To buy", "Route", "JLC stock", "DigiKey stock",
                           "Unit USD", "Ext USD", "Buy now", "Risk"], rows))


def changes_md(data: ad.Data, every: bool) -> str:
    if not data.prev_name or not data.changes:
        return "First check of the 2-RX: there is no earlier one to compare with.\n"
    rows, other = dg.change_rows(data, every)
    if not every:
        rows = dg.changes_rows_deck(data)   # the FPGA row says bought (the user, 2026-12-08), not cannot-build
    if not rows:
        return "No line changed.\n"
    md = md_table(dg.change_head(data), rows)
    tail = "" if every or not other else (f"\n\n{other} more lines moved by 20 % or more, all with over 100 x need; "
                                          "they are in the appendix.")
    return md + tail + "\n"


def facts_for(data: ad.Data, items: list[ad.Item]) -> dict:
    prov = data.provenance.strip() or "No provenance.md in this snapshot."
    prov += (f"\n- routes: parts/out/routes.csv; purchase list: parts/out/purchase_list.csv\n"
             f"- follow-ups: analysis/14_parts_availability/actions.yaml ({len(items)} entries used)\n")
    rest = dg.jlc_rest(data)
    return {
        "snapshot": data.name, "previous": data.prev_name or "none (first check)", "boards": data.boards,
        "n_lines": len(data.lines), "n_items": len(items), "db": data.db, "dk_window": esc(data.dk_window()),
        "check_window": esc(data.check_window()), "stamp": esc(data.stamp()), "sources": esc(data.sources_text),
        "title_answer": esc(dg.answer_title(data)),
        "t_counts": md_table(dg.COUNT_HEAD, dg.counts_rows(data)),
        "caption_answer": esc(f"{len(data.buy_now())} lines are marked buy now and {len(data.at_risk())} are at risk. "
                              f"USD at the unit prices of the check."),
        "t_buy_now": small(md_table(dg.BUY_HEAD, dg.buy_now_rows(data))),
        "jlc_rest": esc(f"{rest['lines']} lines, {rest['units']} units, {dg.money(rest['usd'])} USD"),
        "t_closest": small(md_table(dg.CLOSEST_HEAD, dg.closest_rows(data))),
        "t_global": small(md_table(dg.GLOBAL_HEAD, dg.global_rows(data))),
        "t_replace": small(md_table(dg.REPLACE_HEAD, dg.replace_rows(data))),
        "t_direct": small(md_table(dg.DIRECT_HEAD, dg.direct_rows(data))),
        "t_risk": small(md_table(dg.RISK_HEAD, dg.risk_rows(data))),
        "items_md": "\n".join(item_md(it) for it in items) or "No line needs words.\n",
        "changes_md": changes_md(data, False),
        "decisions_md": "\n".join(f"- {esc(b)}" for b in dg.decisions(data)) + "\n",
        "a_lines": appendix_lines(data), "a_purchase": appendix_purchase(data), "a_changes": small(changes_md(data, True)),
        "a_provenance": "\n".join(f"- {esc(x.lstrip('- '))}" for x in prov.splitlines() if x.strip()) + "\n",
        "shelved": esc(dg.SHELVED),
    }


def write(data: ad.Data, items: list[ad.Item]) -> int:
    f = BUILD / "facts.json"
    facts = facts_for(data, items)
    f.write_text(json.dumps(facts, indent=1))
    return len(facts["items_md"].splitlines())


def main() -> None:
    data = ad.load()
    items = ad.items_or_die(data, warn=lambda m: print(m, file=sys.stderr))
    print(f"writeup facts: items_md {write(data, items)} lines")


if __name__ == "__main__":
    main()
