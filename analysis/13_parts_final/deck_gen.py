"""par-13 step 6: the deck slide list (deck.yaml) of the final parts deck, made from the records.

deck.yaml is written by figures.py (which calls `write`) on every build, so it cannot drift from
decisions.yaml; do not edit it by hand. Run `python deck_gen.py` to write it alone.

Order, as in the Rev A mockup (docs/references/par-13-revA/):
  title; design targets in plain words; the three-page outline (same on both boards, differs by
  board, other changes and the follow-up table); then items 1-19 in order, each with
    summary and board map, schematic (or the reason there is none), options and analysis slides,
    and one follow-up slide per open follow-up.
Every number on a slide is typed in decisions.yaml next to its source; the target values and the
board data come from the target set and the figures.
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
import targets as tg  # noqa: E402

TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"
BOARD = {"2rx": "2-RX", "1rx": "1-RX"}
PAGES = {
    1: "Outline (1 of 3): same change on both boards",
    2: "Outline (2 of 3): decisions that differ by board",
    3: "Outline (3 of 3): other changes, and follow-ups",
}
ROW_H = {1: 0.6, 2: 0.5, 3: 0.5}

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


def outline_slides(items: list[dict]) -> list[dict]:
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
                         "change": chips(it["board_change"]), "bought": chips(it["route"])})
        sl = {"layout": "outline", "title": PAGES[page], "rows": rows, "row_h": ROW_H[page]}
        if page == 3:
            sl["followups"] = {
                "heading": "Follow-ups that come out of these decisions",
                "note": "(each has its own slide at the end of its item's section)",
                "head": ["Follow-up", "From item", "Where it is closed"],
                "rows": [{"what": fu["outline"], "frm": str(it["id"]), "where": fu["closes_short"]}
                         for it in items for fu in it.get("followups") or []]}
        out.append(sl)
    return out


def followup_slide(it: dict, fu: dict) -> dict:
    fields = [["Issue", fu["issue"]]]
    if fu.get("why"):
        fields.append(["Why it matters", fu["why"]])
    fields.append(["What is known", fu["known"]])
    fields += [list(x) for x in fu.get("extra") or []]
    if fu.get("ways"):
        fields.append(["Ways to close it", fu["ways"]])
    fields.append(["Where it closes", fu["closes"]])
    fields.append(["Decision needed", fu["decision"]])
    sl = {"layout": "followup", "title": f"{it['id']}. {fu['slide_title']}", "fields": fields,
          "sources": fu["sources"]}
    if fu.get("figure"):
        sl["figure"] = fu["figure"] + ("" if "/" in fu["figure"] else ".png")
        if fu.get("fig_w"):
            sl["fig_w"] = fu["fig_w"]
    return sl


def fig(name: str) -> str:
    return name if "/" in name else f"{name}.png"


def review_text(names: list[str], status: dict) -> str:
    """'par-14 (blocked), rx1-05 (awaiting review)': each directive with the first words of its Status line
    (the whole line, with its reason, is in decisions.yaml and in the report)."""
    return ", ".join(f"{n} ({status[n].split(':')[0]})" if n in status else n for n in names)


def item_slides(it: dict, variants: dict, status: dict | None = None) -> list[dict]:
    status = status or {}
    n = it["id"]
    stitle = it.get("slide_title") or it["title"]
    out: list[dict] = []
    sm = it["summary"]
    review = it.get("awaiting_review") or []
    mark = f"Not accepted yet: {review_text(review, status)}." if review else ""
    no_sch = it.get("no_schematic")
    if "rows" in sm:
        bm = sm["board_map"]
        rows = [list(r) for r in sm["rows"]]
        if mark:
            rows.append(["Review", mark])
        if no_sch:
            rows.append(["Schematic", f"None. {no_sch}"])
        out.append({"layout": "summary", "title": f"{n}. {stitle}", "rows": rows, "figure": fig(bm["figure"]),
                    "caption": bm["note"], "sources": sm["sources"]})
        if bm["figure"] in variants:
            out.append({"layout": "figure_pair", "title": f"{n}. {it.get('short', stitle.split(':')[0])}: board maps",
                        "figures": [fig(bm["figure"]), variants[bm["figure"]]],
                        "caption": "Left: 2-RX board. Right: 1-RX board, where the parts differ.",
                        "sources": sm["sources"]})
    else:
        bullets = list(sm["bullets"])
        if mark:
            bullets.append(mark)
        if no_sch:
            bullets.append(f"No schematic slide. {no_sch}")
        if sm.get("figure"):
            sl = {"layout": "figure", "title": f"{n}. {stitle}", "figure": fig(sm["figure"]), "bullets": bullets,
                  "sources": sm["sources"]}
            if sm.get("width"):
                sl["width"] = sm["width"]
            out.append(sl)
        else:
            out.append({"layout": "bullet", "title": f"{n}. {stitle}", "bullets": bullets, "sources": sm["sources"]})
    sc = it.get("schematic")
    if sc:
        short = it.get("short", stitle.split(":")[0].split(" (")[0])
        if sc.get("figures"):
            out.append({"layout": "figure_pair", "title": f"{n}. {short}: schematic", "figures": [fig(f) for f in sc["figures"]],
                        "caption": sc["note"], "sources": sc["sources"]})
        else:
            f = sc["figure"]
            if f in variants:
                out.append({"layout": "figure_pair", "title": f"{n}. {short}: schematic",
                            "figures": [fig(f), variants[f]],
                            "caption": sc["note"] + " Left: 2-RX. Right: 1-RX.", "sources": sc["sources"]})
            else:
                out.append({"layout": "figure", "title": f"{n}. {short}: schematic", "figure": fig(f),
                            "caption": sc["note"], "sources": sc["sources"]})
    tcount = 0
    for s in it.get("slides") or []:
        title = f"{n}. {s['title']}"
        if s["type"] == "table":
            tcount += 1
            sl = {"layout": "table", "title": title, "table": f"tables/{it['key']}_{tcount}.csv"}
            for k in ("widths", "size", "max_h", "bold_first", "fill", "fill_sign", "note"):
                if k in s:
                    sl[k] = s[k]
            sl["sources"] = s["sources"]
        elif s["type"] == "figure_bullets":
            sl = {"layout": "figure_bullets", "title": title, "figure": fig(s["figure"]), "bullets": s["bullets"],
                  "sources": s["sources"]}
            if s.get("fig_w"):
                sl["fig_w"] = s["fig_w"]
        else:
            sl = {"layout": "figure", "title": title, "figure": fig(s["figure"]), "sources": s["sources"]}
            sl["bullets" if s.get("bullets") else "caption"] = s.get("bullets") or s.get("note", "")
            if s.get("width"):
                sl["width"] = s["width"]
        out.append(sl)
    out += [followup_slide(it, fu) for fu in it.get("followups") or []]
    return out


def title_slide(dec: dict) -> dict:
    review = sorted({r for it in dec["items"] for r in it.get("awaiting_review") or []})
    pending = [str(it["id"]) for it in dec["items"] if it.get("status") == "pending review"]
    sub = ("2-RX board (LTC2292 ADC) and 1-RX board (AD9237 ADC): parts changed for availability, and why. "
           f"Records as of {dec['as_of']}.")
    if review:
        sub += (f" Not accepted yet: {review_text(review, dec.get('review_status') or {})}, "
                "marked where used.")
    if pending:
        sub += f" Pending review: item {', '.join(pending)}."
    return {"layout": "title", "title": "Final parts for the FMCW3 radar boards (Rev A)", "subtitle": sub,
            "subtitle_pt": 20}


def slides(dec: dict, ts: dict, manifest: dict) -> list[dict]:
    variants = manifest.get("variants_1rx") or {}
    items = dec["items"]
    out = [title_slide(dec), targets_slide(ts)] + outline_slides(items)
    for it in items:
        out += item_slides(it, variants, dec.get("review_status"))
    out.append(reproduce_slide())
    return out


def reproduce_slide() -> dict:
    """The "How to reproduce" slide (par-19): rebuild, the checks, the GUI, the runbook."""
    return {"layout": "steps", "title": "How to reproduce",
            "steps": [
                {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/13_parts_final",
                 "why": "Runs figures.py (board and sheet images by kicad-cli and pcbnew, tables) and deck_gen.py; writes reports/13_parts_final.pdf, .pptx, _ppt.pdf."},
                {"n": 2, "head": "No circuit simulation: check the records the deck is made from",
                 "cmd": "./run parts/final_parts.py --check --offline",
                 "why": "Every changed row of parts/final_parts.csv is in one item of decisions.yaml and agrees with both schematics and the manifest. Tests: tests/test_final_parts.py, test_par13_deck.py, test_par13_figures.py."},
                {"n": 3, "head": "Open it in a GUI: the KiCad editors on the host",
                 "cmd": "kicad/fmcw3.kicad_pcb and kicad-1rx/fmcw3_1rx.kicad_pcb (and the .kicad_sch beside them)",
                 "why": "Find the reference of an item in decisions.yaml. Runbook: analysis/13_parts_final/README.md."}],
            "sources": ["analysis/13_parts_final/README.md"]}


def render(dec: dict, ts: dict, manifest: dict) -> str:
    head = ("# Written by deck_gen.py (called from figures.py) from decisions.yaml; edit those, not this file.\n")
    body = yaml.safe_dump({"template": TEMPLATE, "slides": slides(dec, ts, manifest)}, sort_keys=False,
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
