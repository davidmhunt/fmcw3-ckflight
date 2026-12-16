"""par-22 step 4: the slide list (deck.yaml) of "Changes to the existing 2-RX board", made from the records.

deck.yaml is written by figures.py (which calls `write`) on every build, so it cannot drift from
decisions.yaml; do not edit it by hand. Run `python deck_gen.py` to write it alone.

The deck follows docs/design-review-decks.md and is a reference deck (standard: design-review,
reference: true): one slide per change, no slide cap (the user, 2026-12-08). Order:
  title; purpose and decisions needed; the bottom line (every change with its status and route, in two
  tables); how the list was found; one slide per change tagged "Change N" (a decision or a risk first),
  each with a left table (upstream, now, why, fallback, how it is sourced, status) and the board image
  with the part highlighted on the right; the decisions of 2026-12-03 with their fallbacks; risks and
  actions; a closing slide (the analyses' design changes are added here); Backup: counts per route,
  design targets, every 2-RX line, the shelved 1-RX on one slide, how to reproduce.

The list of changes is not typed here: it is the diff of upstream's schematic against kicad/ made by
net_changes.py on every build, and the build stops when it differs from the `review` entries of
decisions.yaml (a change with no entry, or an entry with no change). Sourcing comes from
parts/out/routes.csv (dated by the stock check).
"""
from __future__ import annotations

import functools
import json
import os
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import targets as tg  # noqa: E402
import route_data as rd  # noqa: E402
import net_changes as nc  # noqa: E402

TEMPLATE = "tools/templates/CPSL@Duke_Template.pptx"
BOARD = {"2rx": "2-RX", "1rx": "1-RX"}
ROUTE_FILL = {"JLC stock": "good", "JLC global sourcing": "orange", "Needs a replacement": "bad",
              "DigiKey, hand-solder": "lilac"}
PILL_FILL = {"Decision needed": "blue", "Marginal": "warn", "Not checked yet": "neutral", "Meets": "good"}
PILL_RANK = {"Decision needed": 0, "Marginal": 1, "Not checked yet": 1, "Meets": 2}
FRONT = 5          # slides before the first change: title, purpose, bottom line (2), how it was found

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


def is_shelved(it: dict) -> bool:
    return bool(it.get("shelved"))


def item_refs_2rx(it: dict) -> list[str]:
    return [str(r) for r in (it.get("refs") or {}).get("2rx", [])]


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
            f"{len(by['set'] + by['derived'])} parameters, named in the last column. "
            f"Open (the user's link budget, placeholders): {', '.join(by['open']) or 'none'}. "
            f"Assumed until set: {', '.join(by['assumed']) or 'none'}.")
    return {"layout": "table", "targets": True, "title": "Design targets", "head": ["Target", "Value", "Parameter name"],
            "rows": rows, "widths": [4.9, 3.6, 4.1], "size": 13, "max_h": 5.4,
            "fill": {0: {"Required": "neutral", "Optional": "neutral"}}, "note": note,
            "sources": ["spec/targets.yaml" if ts["name"] == "default" else f"spec/{ts['name']}.yaml"]}


# ------------------------------------------------------------------------------ the net diff
@functools.lru_cache(maxsize=1)
def net_diff() -> tuple:
    """(rows, errors) of net_changes.net_changes(): upstream's schematic against kicad/ (kicad-cli)."""
    rows, errors = nc.net_changes()
    return tuple(rows), tuple(errors)


def change_ids(rows) -> set:
    """Decision ids (item numbers, or the id of a net_change_decisions entry) the diff matched."""
    return {i for r in rows for i in r["items"]}


def field_summary(rows) -> tuple[int, int]:
    """(structural changes, parts with field-only changes) of the diff."""
    s = nc.summary(list(rows))
    return len(s["structural"]), len(s["field_refs"])


def ordered_changes(dec: dict, rows=None, errors=None) -> list:
    """The ids of the changes in slide order. Stops when the diff and the review entries disagree."""
    if rows is None:
        rows, errors = net_diff()
    review = dec["review"]
    problems = list(errors or [])
    found = change_ids(rows)
    have = set(review["changes"])
    for i in sorted(found - have, key=str):
        problems.append(f"change {i} is in the diff of upstream against kicad/ and has no entry under review.changes")
    for i in sorted(have - found, key=str):
        problems.append(f"review.changes has {i} and the diff of upstream against kicad/ does not")
    order = list(review["order"])
    if sorted(order, key=str) != sorted(have, key=str):
        problems.append("review.order and review.changes name different changes")
    ranks = [PILL_RANK[review["changes"][i]["pill"]] for i in order if i in review["changes"]]
    if ranks != sorted(ranks):
        problems.append("review.order puts a change that meets before one with a decision or a risk")
    if problems:
        raise SystemExit("deck_gen: " + "; ".join(problems))
    return order


def refs_of(dec: dict, cid) -> list[str]:
    for it in dec["items"]:
        if it["id"] == cid:
            return item_refs_2rx(it)
    for extra in dec.get("net_change_decisions") or []:
        if extra["id"] == cid:
            return [str(r) for r in extra["refs"]]
    raise KeyError(cid)


def item_of(dec: dict, cid):
    return next((it for it in dec["items"] if it["id"] == cid), None)


# ------------------------------------------------------------------------------ sourcing text
def day_of(rt: rd.Routes) -> str:
    return rt.db


def line_detail(r: dict) -> str:
    dk = r["dk_stock"] if r["dk_stock"] != "" else ("not listed" if r["dk_checked"] else "not asked")
    out = f"{rd.LABEL[r['route']]}: {r['mpn']}, need {r['need']}"
    if r["spares"] not in ("", "0"):
        out += f" + {r['spares']} spare"
    if r["held"]:
        out += f", {r['held']} held"
    return out + f"; JLC {r['jlc_stock'] or 0}, DigiKey {dk}"


def route_line(rt: rd.Routes, refs: list[str]) -> str:
    """The Sourcing row of a change: the principal line with its stock, the other lines by route, the day of the check."""
    lines = list({r["refs"]: r for r in (rt.by_ref[x] for x in refs if x in rt.by_ref)}.values())
    if not lines:
        return "Not bought for the 2-RX."
    day = f" (checked {day_of(rt)})"
    if len(lines) > 4:
        return f"{' and '.join(rd.LABEL[k] for k in rt.routes_of(refs))}, {len(lines)} lines of the 2-RX{day}."
    out = line_detail(lines[0])
    if len(lines) > 1:
        rest = [rd.LABEL[k] for k in dict.fromkeys(r["route"] for r in lines[1:])]
        out += f"; {len(lines) - 1} more line{'s' if len(lines) > 2 else ''}: {' and '.join(rest)}"
    return out + day


def route_short(rt: rd.Routes, refs: list[str]) -> str:
    return " and ".join(rt.chips(refs)) if rt.routes_of(refs) else "Not bought"


# ------------------------------------------------------------------------------ slides
def title_slide() -> dict:
    return {"layout": "title", "title": "Changes to the existing 2-RX board", "subtitle": "Prepared by: David Hunt"}


def purpose_slide(dec: dict, n: int) -> dict:
    asks = dec["review"]["asks"]
    bullets = [f"Reviewed: the {n} changes to the existing 2-RX board, each against upstream's schematic: what upstream had, "
               "what the board has now, why, the fallback and how it is bought.",
               "Not covered: the shelved board and the design changes the analyses find; those are added here as found.",
               "Decisions asked, each with the recommendation:"]
    bullets += [f"{i}. {a['ask']} {a['rec']}" for i, a in enumerate(asks, 1)]
    return {"layout": "bullet", "title": "Purpose and decisions needed", "bullets": bullets,
            "sources": ["parts/reports/decisions/decisions.yaml (review.asks)"]}


def bottom_rows(dec: dict, order: list, rt: rd.Routes) -> list[list[str]]:
    rv = dec["review"]["changes"]
    return [[f"Change {k}", rv[cid]["bottom"], rv[cid]["pill"], route_short(rt, refs_of(dec, cid)), str(FRONT + k)]
            for k, cid in enumerate(order, 1)]


def bottom_slides(dec: dict, order: list, rt: rd.Routes, rows) -> list[dict]:
    allrows = bottom_rows(dec, order, rt)
    pills = [r[2] for r in allrows]
    nd, nm, ne = pills.count("Decision needed"), pills.count("Marginal") + pills.count("Not checked yet"), pills.count("Meets")
    nstruct, nfields = field_summary(rows)
    head = ["Change", "What changed", "Status", "How it is bought", "Slide"]
    widths = [1.2, 5.6, 1.9, 3.0, 0.9]
    fill = {2: PILL_FILL, 3: ROUTE_FILL}
    src = ["parts/reports/decisions/build/net_changes.csv", "parts/out/routes.csv"]
    first = [r for r in allrows if PILL_RANK[r[2]] < 2]
    rest = [r for r in allrows if PILL_RANK[r[2]] == 2]
    rest.append(["All", f"Part number and supplier fields only, on {nfields} parts (summary row, no slide)", "Information",
                 "As the part", "Backup"])
    note = (f"Stock: JLC database of {rt.db}. Slide numbers are the slides of the change. The diff finds {nstruct} "
            "parts whose part, value or footprint differs; the rest of the changes are part numbers and decisions.")
    return [
        {"layout": "table", "title": f"Bottom line: {nd} decisions, {nm} risks, {ne} meet",
         "head": head, "rows": first, "widths": widths, "size": 12, "max_h": 5.6, "fill": fill, "note": note, "sources": src},
        {"layout": "table", "title": f"Bottom line (2): the other {ne} changes meet",
         "head": head, "rows": rest, "widths": widths, "size": 12, "max_h": 5.6, "fill": fill, "sources": src},
    ]


def method_slide(rows, rt: rd.Routes) -> dict:
    nstruct, nfields = field_summary(rows)
    return {"layout": "method", "title": "The changes are a diff against upstream",
            "steps": [
                {"head": "Export both", "lines": ["Upstream's schematic at the commit the fork started from",
                                                  "The schematic of the 2-RX board today",
                                                  "Both read as netlists by KiCad's command line"]},
                {"head": "Compare per part", "lines": ["Added, removed or changed part, value or footprint",
                                                       f"{nstruct} such changes; {nfields} parts differ in supplier fields only",
                                                       "Fields only: one summary row, no slide"]},
                {"head": "Match to decisions", "lines": ["Each change is matched to the decision that made it",
                                                         "A change with no decision, or a decision with no change, stops the build",
                                                         f"Sourcing is from the stock check of {rt.db}"]},
            ],
            "rule_head": ["Status", "Means", "Reviewer action"],
            "rules": [["Decision needed", "A choice is open on this change", "Answer it on the slide"],
                      ["Marginal", "A risk is named on the slide", "Accept it or change the part"],
                      ["Not checked yet", "No simulation covers the change", "Run the check"],
                      ["Meets", "Decided and nothing is open", "None"]],
            "sources": ["parts/reports/decisions/net_changes.py", "docs/surveys/upstream-survey.md"]}


def fig(name: str) -> str:
    return name if "/" in name else f"{name}.png"


def change_slide(dec: dict, cid, k: int, rt: rd.Routes) -> dict:
    ch = dec["review"]["changes"][cid]
    it = item_of(dec, cid)
    refs = refs_of(dec, cid)
    sm = (it or {}).get("summary") or {}
    figure = ch.get("figure") or (sm.get("board_map") or {}).get("figure") or sm.get("figure")
    if not figure:
        raise SystemExit(f"deck_gen: change {cid} has no board image (review.changes.{cid}.figure)")
    fields = [["Upstream", ch["upstream"]], ["Now", ch["now"]], ["Why", ch["why"]]]
    if ch.get("open"):
        fields.append(["Decision" if ch["pill"] == "Decision needed" else "Risk", ch["open"]])
    fields += [["Fallback", ch["fallback"]], ["Sourcing", route_line(rt, refs)],
               ["Status", f"{ch['pill']}. {ch['status']}"]]
    src = ["parts/reports/decisions/decisions.yaml", "parts/out/routes.csv"]
    src += [s for s in ((it or {}).get("summary") or {}).get("sources", []) if s not in src][:4]
    return {"layout": "followup", "tag": f"Change {k}", "title": ch["slide_title"], "fields": fields,
            "figure": fig(figure), "fig_w": 5.0, "change": cid, "sources": src}


def sourcing_decisions_slide(dec: dict) -> dict:
    return {"layout": "table", "title": "Decisions of 2026-12-03 and their fallbacks",
            "head": ["Date", "Decision", "Why", "Fallback"], "rows": [list(r) for r in dec["review"]["sourcing_decisions"]],
            "widths": [1.2, 4.6, 3.6, 3.2], "size": 12, "max_h": 5.6,
            "note": "Each decision with its reason and its fallback; the changes they touch are the ADC, the TX attenuator and the 10 V regulator.",
            "sources": sorted({s for d in dec["sourcing"] if d["id"] != "shelved" for s in d.get("sources") or []})}


def risks_slide(dec: dict) -> dict:
    rows = [list(r) for r in dec["review"]["risks"]]
    return {"layout": "table", "title": f"Risks and actions: {len(rows)} items before the order",
            "head": ["Open item", "Owner", "What closes it", "By when"], "rows": rows,
            "widths": [4.6, 1.2, 5.4, 1.4], "size": 12, "max_h": 5.6,
            "sources": ["parts/reports/decisions/decisions.yaml (review.risks)"]}


def closing_slide(n: int) -> dict:
    return {"layout": "bullet", "title": "Analysis design changes are added to this deck",
            "bullets": ["This deck stays the one review of changes to the existing 2-RX board.",
                        "The analyses list the design changes they find. Each one is added here as a change with its own slide "
                        "and the same fields: upstream, now, why, fallback, sourcing and status.",
                        f"Until then the list is the {n} changes above, found by the diff against upstream's schematic."],
            "sources": ["parts/reports/decisions/net_changes.py"]}


def counts_slide(rt: rd.Routes) -> dict:
    c = rt.counts()
    rows = [[rd.LABEL[k], str(c[k]["lines"]), str(c[k]["to_buy"]), str(c[k]["units"]), f"{c[k]['usd']:,.2f}"] for k in rd.ROUTES]
    rows.append(["All", str(sum(x["lines"] for x in c.values())), str(sum(x["to_buy"] for x in c.values())),
                 str(sum(x["units"] for x in c.values())), f"{sum(x['usd'] for x in c.values()):,.2f}"])
    return {"layout": "table", "title": f"Lines per route: {c['jlc-stock']['lines']} stock, "
                                        f"{c['global-sourcing']['lines']} sourced, {c['needs-replacement']['lines']} replaced",
            "head": ["Route", "Lines", "Lines to buy", "Units to buy", "USD"], "rows": rows,
            "widths": [3.6, 1.4, 1.8, 1.8, 2.0], "size": 14, "fill": {0: ROUTE_FILL}, "max_h": 3.6,
            "note": f"Lines of the 2-RX, {rt.boards} boards, each in one route. Stock: {rt.stamp()}. Report 14 has every route in full.",
            "sources": ["parts/out/routes.csv", "parts/out/purchase_list.csv"]}


def parts_table_slide(rt: rd.Routes) -> dict:
    order = {k: i for i, k in enumerate(rd.WORST_FIRST)}
    rows = []
    for r in sorted(rt.lines, key=lambda r: (order[r["route"]], r["refs"])):
        refs = r["refs"].split(";")
        shown = ", ".join(refs[:4]) + (f" and {len(refs) - 4} more" if len(refs) > 4 else "")
        dk = r["dk_stock"] if r["dk_stock"] != "" else "-"
        rows.append([shown, r["mpn"], rd.LABEL[r["route"]], f"{r['need']} + {r['spares']}", f"{r['jlc_stock'] or 0} / {dk}"])
    return {"layout": "table", "title": "Every 2-RX line, its route and its stock", "head": ["Refs", "Part", "Route", "Need + spare", "Stock JLC / DigiKey"],
            "rows": rows, "widths": [3.0, 3.6, 2.4, 1.4, 2.2], "size": 10, "max_h": 5.4, "fill": {2: ROUTE_FILL},
            "note": f"Stock: {rt.stamp()}. Need is for {rt.boards} boards.", "sources": ["parts/out/routes.csv"]}


def shelved_slide(items: list[dict], dec: dict) -> dict:
    rows = [[str(it["id"]), it["title"], it["reason"], "; ".join(it.get("decided") or [])[:90]] for it in items if is_shelved(it)]
    d = next(d for d in dec["sourcing"] if d["id"] == "shelved")
    return {"layout": "table", "title": "The 1-RX items, shelved 2026-12-08", "head": ["Item", "Decision", "What it was", "Decided"],
            "rows": rows, "widths": [0.7, 4.3, 5.1, 2.5], "size": 11, "max_h": 4.4,
            "note": d["decision"] + " Its record stays in the register; nothing is bought for it.",
            "sources": ["parts/reports/decisions/decisions.yaml", "docs/history/directives/rx1-07.md"]}


def reproduce_slide() -> dict:
    """The "How to reproduce" slide (par-19): rebuild, the checks, the GUI, the runbook."""
    return {"layout": "steps", "title": "How to reproduce",
            "steps": [
                {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py parts/reports/decisions",
                 "why": "Runs net_changes.py, figures.py (board and sheet images by kicad-cli and pcbnew, tables) and deck_gen.py; writes reports/parts/decisions.pdf, .pptx, _ppt.pdf. The routes come from parts/out/routes.csv."},
                {"n": 2, "head": "Check the list of changes against upstream", "cmd": "./run parts/reports/decisions/net_changes.py --check",
                 "why": "Diffs upstream's schematic (commit 5fba6a3) against kicad/ per refdes and matches each change to decisions.yaml. Tests: tests/test_net_changes.py, test_par13_deck.py, test_deck_standard.py."},
                {"n": 3, "head": "Open it in a GUI: the KiCad editors on the host",
                 "cmd": "kicad/fmcw3.kicad_pcb and kicad/fmcw3.kicad_sch",
                 "why": "Find the reference of a change in decisions.yaml (review.changes). Runbook: parts/reports/decisions/README.md."}],
            "sources": ["parts/reports/decisions/README.md"]}


def slides(dec: dict, ts: dict, manifest: dict, rt: rd.Routes | None = None, diff=None) -> list[dict]:
    rt = rt or rd.load()
    rows, errors = diff if diff is not None else net_diff()
    order = ordered_changes(dec, rows, errors)
    out = [title_slide(), purpose_slide(dec, len(order))] + bottom_slides(dec, order, rt, rows) + [method_slide(rows, rt)]
    assert len(out) == FRONT
    out += [change_slide(dec, cid, k, rt) for k, cid in enumerate(order, 1)]
    out += [sourcing_decisions_slide(dec), risks_slide(dec), closing_slide(len(order))]
    out.append({"layout": "bullet", "title": "Backup",
                "bullets": ["Counts per route, the design targets, every 2-RX line, the shelved board and how to reproduce."]})
    out += [counts_slide(rt), targets_slide(ts), parts_table_slide(rt), shelved_slide(dec["items"], dec), reproduce_slide()]
    return out


def render(dec: dict, ts: dict, manifest: dict, rt: rd.Routes | None = None, diff=None) -> str:
    head = ("# Written by deck_gen.py (called from figures.py) from decisions.yaml, the diff of upstream's schematic against kicad/\n"
            "# and parts/out/routes.csv; edit those, not this file.\n")
    body = yaml.safe_dump({"template": TEMPLATE, "standard": "design-review", "reference": True,
                           "slides": slides(dec, ts, manifest, rt, diff)}, sort_keys=False, allow_unicode=True, width=10_000)
    return head + body


def write(dec: dict, ts: dict, manifest: dict) -> int:
    rows, errors = net_diff()
    nc.write_csv(list(rows), HERE / "build" / "net_changes.csv")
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
