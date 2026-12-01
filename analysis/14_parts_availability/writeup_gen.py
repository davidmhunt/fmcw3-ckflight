"""par-14 step 3: the report text of the parts-availability report (writeup.md), from the same
snapshot, actions.yaml and text builders (deck_gen.py) as the deck.

figures.py calls `write` after the deck. It writes build/facts.json, whose keys writeup.md names
with {{fact:KEY}}:

    snapshot, jlc_database_date, db_text, dk_text, previous, boards, spares, n_items, n_lines,
    lag_note, sources                  the snapshot in words
    t_glance, t_counts                 at a glance: the facts and the status counts per board
    t_rules                            how each line is checked: the status rules
    t_outline                          the lines that need a decision
    items_md                           one section per entry: summary, board map, chart or
                                       schematic, follow-up
    t_closest, t_shared, t_outside     closest calls, both boards on one JLC stock, bought outside
    changes_md                         the changes the deck shows
    a_lines_2rx, a_lines_1rx           appendix: every line per board with need, stock,
                                       inventory, route, status and fallback
    a_shared, a_changes, a_provenance  appendix: shared.csv, every change, the snapshot provenance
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
    w = [min(max([7, len(str(header[i]))] + [len(r[i]) for r in cells]), 30) for i in range(n)]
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


def src_line(text: str) -> str:
    return f"*Sources:* {esc(text)}\n"


# ------------------------------------------------------------------------------ sections
def item_md(it: ad.Item) -> str:
    d, e, n = it.data, it.e, it.n
    out = [f"## {n}. {esc(it.text('title'))}: {esc(it.status_phrase())}\n",
           f"**Boards:** {esc(it.boards_chip())}. **How it is bought:** "
           f"{esc('; '.join(dg.yaml_list(it.bought_chips())))}. **Status:** {esc(d.label(it.status))}. "
           f"**Action:** {esc(it.text('action'))}.\n",
           "### Summary and where it is on the board\n", labelled(dg.summary_rows(it)),
           image(dg.map_name(it), it.text("map_note") or f"{ad.BOARD[it.boards[0]]} board.")]
    ch = dg.chart_name(it)
    if ch.startswith("sch_"):
        out += ["### Schematic\n", image(ch, str(e["schematic"].get("note", "")), 85)]
    elif ch:
        out += ["### Need against stock\n" if not ch.startswith("stock_shared_") else
                "### Both boards against one stock\n", image(ch, f"{e['name']}: need against stock", 60),
                "\n".join(f"- {esc(b)}" for b in dg.chart_bullets(it)) + "\n"]
    out += [f"### Follow-up: {esc(it.text('followup_title'))}\n", labelled(dg.followup_fields(it)),
            src_line(dg.item_sources(it))]
    return "\n".join(out)


def counts_table(data: ad.Data) -> str:
    rows = []
    for code in ad.ORDER:
        v = [sum(r["board"] == b and r["status"] == code for r in data.all_lines) for b in ad.BOARDS]
        rows.append([data.label(code)] + [str(x) for x in v] + [str(sum(v))])
    rows.append(["Lines"] + [str(sum(r["board"] == b for r in data.all_lines)) for b in ad.BOARDS]
                + [str(len(data.all_lines))])
    return md_table(["Status", "2-RX", "1-RX", "Both"], rows)


def appendix_lines(data: ad.Data, board: str) -> str:
    rs = sorted([r for r in data.all_lines if r["board"] == board], key=lambda r: (ad.ORDER.index(r["status"]), r["refs"]))
    rows = [[dg.refs_text(r["refs"]), r["chosen_mpn"], r["route"] or "-", str(r["need"]) if r["route"] else "-",
             ad.fmt(r["stock"]) if r["route"] else "-",
             str(r["inventory_used"]) if r["route"] == "jlc-library" else "-", data.label(r["status"]),
             r.get("fallback") or "-"] for r in rs]
    return small(md_table(["Refs", "Part", "Route", "Need", "Stock", "Inventory", "Status", "Fallback"], rows))


def appendix_shared(data: ad.Data) -> str:
    rows = [[s["mpn"], s["lcsc"], s["route"], dg.refs_text(s["refs_2rx"]), dg.refs_text(s["refs_1rx"]),
             str(s["need_2rx"]), str(s["need_1rx"]), str(s["combined_need"]), ad.fmt(s["jlc_stock"]),
             str(s["inventory"]), ad.fmt(s["stock"]), data.label(s["status"])] for s in data.shared]
    return small(md_table(["MPN", "LCSC", "Route", "2-RX refs", "1-RX refs", "Need 2-RX", "Need 1-RX", "Combined",
                           "JLC stock", "Bought", "Stock", "Status"], rows))


def changes_md(data: ad.Data, every: bool) -> str:
    if not data.prev_name:
        return "First snapshot: there is no earlier one to compare with.\n"
    rows, other = dg.change_rows(data, every)
    if not rows:
        return "No line changed.\n" if every else (
            f"No line changed status, and no line under 100 x need moved by 20 % or more"
            f"{f' ({other} lines over 100 x need moved by 20 % or more; see the appendix)' if other else ''}.\n")
    p, s = data.prev_name, data.name
    md = md_table(["Board", "Refs", "Part", f"Stock {p}", f"Stock {s}", "Need", f"Status {p}", f"Status {s}"], rows)
    tail = "" if every or not other else (f"\n\n{other} more lines moved by 20 % or more, all with over 100 x need; "
                                          "they are in the appendix.")
    return md + tail + "\n"


def facts_for(data: ad.Data, items: list[ad.Item]) -> dict:
    gl = dg.glance_slide(data, items)
    rules = dg.method_slide(data)["rules"]
    outline = [[str(it.n), it.text("title"), it.boards_chip(), "; ".join(dg.yaml_list(it.bought_chips())),
                data.label(it.status), it.text("action"), it.text("outline")] for it in items]
    prov = data.provenance.strip() or "No provenance.md in this snapshot."
    prov += (f"\n- check across both boards: {data.shared_source}\n- changes: {data.changes_source}\n"
             f"- follow-ups: analysis/14_parts_availability/actions.yaml ({len(items)} entries used)\n")
    return {
        "snapshot": data.name, "jlc_database_date": data.db, "db_text": clean(data.db_text()),
        "dk_text": clean(data.dk_text()), "previous": data.prev_name or "none (first snapshot)",
        "boards": data.boards, "spares": data.spares, "factor": dg.factor(), "n_items": len(items), "n_lines": len(data.lines),
        "lag_note": clean(ad.av.LAG_NOTE), "sources": esc(data.sources()),
        "glance_caption": esc(gl["caption"]),
        "t_glance": labelled(gl["facts"]), "t_counts": counts_table(data),
        "t_rules": md_table(["Status", "Means", "Action"], rules),
        "t_outline": small(md_table(["No", "Line", "Boards", "How it is bought", "Status", "Action", "In short"], outline)),
        "items_md": "\n".join(item_md(it) for it in items) or "No line needs a decision.\n",
        "t_closest": md_table(["Board", "Refs", "Part", "How it is bought", "Need", "Stock", "Stock / need"],
                              dg.closest_rows(data)),
        "t_shared": md_table(["Part", "Where", "Need, both boards", "JLC stock + bought", "Stock / need",
                              "Status, both boards"], dg.shared_rows(data)) if dg.shared_rows(data) else
        f"No part on both boards is under {ad.SHARED_LIST_BELOW} x the combined need.",
        "n_shared": len(data.shared), "shared_below": ad.SHARED_LIST_BELOW,
        "t_outside": small(md_table(["Board", "Refs", "Part", "How it is bought", "Need", "Have", "From", "Status"],
                                    dg.outside_rows(data))),
        "changes_md": changes_md(data, False),
        "a_lines_2rx": appendix_lines(data, "2rx"), "a_lines_1rx": appendix_lines(data, "1rx"),
        "a_shared": appendix_shared(data), "a_changes": small(changes_md(data, True)),
        "a_provenance": "\n".join(f"- {esc(x.lstrip('- '))}" for x in prov.splitlines() if x.strip()) + "\n",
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
