"""Tables, figures, facts, report text and deck.yaml of the requirements report (spec-01 step 6).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the
target set). The deck and report read like the final parts deck (analysis/13_parts_final): a numbered outline
of the requirements with what the board does today, one slide per requirement or small group with a table on
the left and a chart or board image on the right, the board parameter sheet in grouped tables, the findings
and the open items.

Reads docs/requirements.md (the requirement table, the open items), docs/board-parameters.md (the parameter
sheet), analysis/targets/NAME.yaml through tools/targets.py, analysis/targets/limits.yaml through
tools/limits.py, the findings register, capability/*.csv and capability.json, kicad/fmcw3.kicad_pcb (headless,
through analysis/13_parts_final: board_geom.py and figures.board_geometry) and plain.yaml (the plain titles
and text; every number in it is a {token} filled from the files above). Writes build/*.csv, build/*.png,
build/facts.json (the report text too) and deck.yaml. Nothing is typed by hand into the report except the
commentary of writeup.md and plain.yaml.

The capability charts come from capability.py: for the default set the committed files in capability/ are
used as they are; for another set capability.py is run into build/cap/ (so the committed files do not move).
"""
import csv
import importlib.util
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILD = HERE / "build"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(HERE))
import deck_figs as df  # noqa: E402
import limits as lm  # noqa: E402
import render_findings as rf  # noqa: E402
import targets as tg  # noqa: E402

NAME = os.environ.get("FMCW_TARGETS", "default")
REQ_MD = REPO / "docs" / "requirements.md"
BP_MD = REPO / "docs" / "board-parameters.md"
DIRECTIVE = re.compile(r"\b(spec-01|ana-0\d|lay-0\d|par-\d\d)\b")
SPECIAL = {"→": "->", "×": "x", "–": "-", "—": "-", "−": "-", "≈": "~", "≥": ">=",
           "≤": "<=", "µ": "u", "μ": "u", "Ω": "ohm", "°": " deg", "±": "+/-",
           "’": "'", "‘": "'", "“": '"', "”": '"'}
IMPACT_ORDER = ("likely", "possible", "firmware", "record", "closed")
IMPACT_FILL = {"board change likely": "bad", "board change possible": "orange", "firmware or script": "lilac",
               "measure or record": "neutral", "closed": "good"}
SHEET_FILL = {"provisional": "warn", "estimate": "orange", "open": "lavender"}
OWNER_FILL = {"you": "orange", "analysis": "neutral", "firmware": "lavender"}
SOURCES_OUTLINE = ("docs/requirements.md (REQ-01 to REQ-11); analysis/targets/default.yaml; "
                   "runs/spec-01/notes.md (the user's answers, 2026-12-08)")


def die(msg):
    raise SystemExit(f"error: figures.py: {msg}")


def clean(s):
    s = str(s if s is not None else "").replace("`", "").replace("**", "").strip()
    for k, v in SPECIAL.items():
        s = s.replace(k, v)
    return " ".join(s.split())


def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def md_rows(path, prefix):
    """Cells of every markdown table row of `path` whose first cell starts with `prefix`."""
    out = []
    for line in path.read_text().splitlines():
        if line.startswith("| " + prefix):
            out.append([clean(c) for c in line.strip().strip("|").split("|")])
    return out


def md_bullets(path, heading):
    """The bullets (continuation lines joined) under the `## heading` section of a markdown file."""
    out, on = [], False
    for line in path.read_text().splitlines():
        if line.startswith("## "):
            on = line[3:].strip() == heading
            continue
        if not on:
            continue
        if line.startswith("- "):
            out.append(line[2:].strip())
        elif line.startswith("  ") and out:
            out[-1] += " " + line.strip()
    return [clean(b) for b in out]


def md_table(head, rows, widths=None):
    """A pipe table; the dashes of the separator carry the relative column widths (pandoc)."""
    esc = lambda c: clean(c).replace("|", "\\|")  # noqa: E731
    n = len(head)
    ws = widths or [1] * n
    tot = sum(ws)
    sep = "|" + "|".join("-" * max(3, round(60 * w / tot)) for w in ws) + "|"
    out = ["| " + " | ".join(esc(h) for h in head) + " |", sep]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def num(x, nd=6):
    return "" if x is None else f"{x:,.{nd}g}"


def pre(p):
    return {"min": ">= ", "max": "<= "}.get(p.get("bound"), "")


def capability_dir(ts_name):
    """Where the capability figures of this target set are: the committed folder for the default set."""
    if ts_name == "default":
        return HERE / "capability"
    spec = importlib.util.spec_from_file_location("cap30", HERE / "capability.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cap30"] = mod
    spec.loader.exec_module(mod)
    mod.run(ts_name, BUILD / "cap")
    return BUILD / "cap"


def words_of(ids, dw, limit=2):
    """Directive ids in words (each once, in order of first mention, at most `limit`)."""
    out = []
    for i in ids:
        w = dw.get(i, i)
        if w not in out:
            out.append(w)
    return ", ".join(out[:limit])


class Text:
    """plain.yaml text with its {tokens} filled from the values dict."""

    def __init__(self, values):
        self.v = values

    def __call__(self, s):
        try:
            return clean(str(s).format(**self.v))
        except (KeyError, IndexError, ValueError) as e:
            die(f"plain.yaml: cannot fill {s!r}: {e}")


def purpose_slide(P, T):
    """Slide 2 of the design-review standard (docs/design-review-decks.md): what is reviewed, what is asked."""
    mine = [T(a) for a, owner, _ in P["open_items"] if owner == "You"]
    asks = {a: c for a, owner, c in P["open_items"] if owner == "You"}
    return {"layout": "summary", "title": "Purpose and decisions needed", "val_w": 10.0, "size": 14, "rows": [
        ["This review", "What the 2-RX board must do for a drone-mounted synthetic-aperture radar: 11 requirements, where the "
                        "board stands against each today, the parameters it gives your link budget, and the findings that may "
                        "change the board."],
        ["Not covered", "Range, antennas, the chirp and the regulatory position are yours to design (Backup)."],
    ] + [[f"Decision {i}", f"{T(a)}: {T(c)}"] for i, (a, c) in enumerate(asks.items(), 1)] + [
        ["Recommendation", "Hold the requirements as they stand; the analyses now check the board against them, and their "
                           "change list closes the gaps."],
    ], "sources": "docs/requirements.md (open items); docs/design-review-decks.md"}


def bottom_line_slide(P, T):
    """Slide 3: every requirement in one of the status groups, by number."""
    order = [("Gap", "Gap"), ("Meets, thin margin", "Marginal"), ("Meets", "Meets"), ("Not checked yet", "Not checked yet")]
    what = {"Gap": "The board as built falls short; the IF chain values and the firmware filter change.",
            "Meets, thin margin": "Meets at the typical case only; the worst case is probably short.",
            "Meets": "Meets on paper; the analyses confirm it over temperature.",
            "Not checked yet": "No model has checked these yet; each names the analysis that will."}
    rows = []
    for key, label in order:
        items = sorted((r["n"], T(r["title"]).split(":")[0]) for r in P["requirements"].values() if r["today"] == key)
        if items:
            rows.append([f"{label} ({len(items)})", "; ".join(f"{n} {name}" for n, name in items) + ". " + what[key]])
    n = {k: sum(r["today"] == k for r in P["requirements"].values()) for k, _ in order}
    return {"layout": "summary", "title": f"Bottom line: {n['Gap']} gaps and {n['Meets, thin margin']} thin margin today", "val_w": 10.0,
            "size": 14, "rows": rows, "sources": "docs/requirements.md; analysis/30_requirements/plain.yaml (board today)"}


def main():
    BUILD.mkdir(exist_ok=True)
    ts = tg.load(NAME)
    lims = lm.load(NAME)
    capdir = capability_dir(NAME)
    design = ts["design"]
    P = yaml.safe_load((HERE / "plain.yaml").read_text())
    cap = json.loads((capdir / "capability.json").read_text())
    dw = P["directive_words"]
    tv = lambda k: tg.value(ts, k)  # noqa: E731

    # ---- the files on record
    reqs = {r[0]: r for r in md_rows(REQ_MD, "REQ-")}
    if len(reqs) != 11 or set(reqs) != set(P["requirements"]):
        die("plain.yaml and docs/requirements.md must carry the same REQ-01 to REQ-10")
    bp = {r[0]: r for r in md_rows(BP_MD, "BP-")}
    # BP-01's value cell is prose (typical and worst case); the number comes from the RF-chain record it cites
    # (the typical of record: the RF chain's survey cascade over REQ-01, the PA on its S-parameter file; not the matched dB cascade)
    tx_typ_dbm = float(json.loads((REPO / "analysis" / "33_rf_chain" / "sim" / "survey_cascade.json").read_text())["summary"]["tx_typ_5p8_dbm"])
    grouped = [i for g in P["sheet_groups"] for i in g["rows"]]
    if sorted(grouped) != sorted(bp) or sorted(P["sheet_labels"]) != sorted(bp):
        die("plain.yaml sheet_groups and sheet_labels must cover every row of docs/board-parameters.md once")
    fs = rf.load()
    if sorted(P["findings"]) != sorted(f["id"] for f in fs):
        die("plain.yaml findings must carry every id of the findings register")
    open_items = md_bullets(REQ_MD, "Open items")

    # ---- board geometry and the figures
    F = df.load13()
    g = F.board_geometry("2rx")
    p_if = {"if_min": tv("if_min_hz"), "if_max": tv("if_max_hz"), "if_goal": tv("if_max_stretch_hz"),
            "hi3": cap["if_edges"]["2rx"]["analog_high_3db_hz"]}
    ifr = df.read_csv(capdir / "if_response.csv")
    fq = [float(r["freq_hz"]) for r in ifr]
    an = [float(r["analog_db_re_100khz"]) for r in ifr]
    j = min(range(len(fq)), key=lambda i: abs(math.log(fq[i] / p_if["if_max"])))
    p_if["db2"] = an[j]
    f0, f1 = tv("freq_min_ghz"), tv("freq_max_ghz")
    rate_today = cap["if_edges"]["2rx"]["output_rate_hz"] / 1e6
    ceil = cap["fw_stream_ceiling"]["ctrl_ceiling_mbyte_s"]
    out_rate = lm.value(lims, "output_rate_hz") / 1e6
    out_rate_goal = lm.value(lims, "output_rate_hz", True) / 1e6
    stream = lm.value(lims, "host_stream_min_mbyte_s")
    stream_goal = lm.value(lims, "host_stream_min_mbyte_s", True)

    f_if = [1e6, tv("if_max_hz"), tv("if_max_stretch_hz"), 5e6]
    tag = {f_if[1]: " (required)", f_if[2]: " (goal)"}
    trade, trade_rows = [], []
    for k, f in enumerate(f_if):
        x = lm.if_trade(ts, f)
        beam = "any beam" if x["any_beam"] else f"beam {x['beam_deg']:.0f} deg"
        trade.append({"label": f"{f / 1e6:g} MHz{tag.get(f, '')}", "t_ms": x["t_s"] * 1e3, "beam": beam,
                      "colour": df.NAVY if f == tv("if_max_hz") else (df.TEAL if f == tv("if_max_stretch_hz") else df.GREY)})
        trade_rows.append([f"{f / 1e6:g} MHz{tag.get(f, '')}", f"{x['t_s'] * 1e3:.2f} ms", f"{x['prf_hz']:.0f} Hz",
                           "any" if x["any_beam"] else f"{x['beam_deg']:.0f} degrees",
                           f"{x['fs_actual_hz'] / 1e6:.3g} MSPS", f"{x['stream_mbyte_s']:.3g} MB/s"])
    write("if_trade.csv", ["IF maximum", "Ramp time at least", "Repetition rate", "Widest beam", "Sample rate", "Host stream"], trade_rows)

    nf = cap["headline"]["nf_db"]["2rx"]
    nfv = [nf["as_built_ltc2292"], nf["ideal_ltc2292"], nf["rf_only"]]
    df.band(P["constants"], {"f0": f0, "f1": f1})
    df.if_band(p_if, ifr)
    df.if_trade(trade)
    df.rate_stream({"rate": [rate_today, out_rate, out_rate_goal], "stream": [round(ceil, 2), stream, stream_goal]})
    df.ambient({"req": (tv("ambient_min_c"), tv("ambient_max_c")), "goal": (tv("ambient_goal_min_c"), tv("ambient_goal_max_c"))})
    df.nf_filter(nfv)
    df.board_tx(F, g)
    df.board_if(F, g)
    df.board_power(F, g)
    w_mm, h_mm = df.board_outline(F, g, tv("board_growth_mm"))

    # ---- the values the plain text refers to
    corners = bp["BP-02"][2].replace(" and ", " to ")
    values = {
        "res_m": tg.range_resolution_m(ts), "range_per_ms": lm.value(lims, "range_per_ms_at_if_max_m"),
        "range_per_ms_goal": lm.value(lims, "range_per_ms_at_if_max_m", True), "prf": lm.value(lims, "prf_min_any_beam_hz"),
        "if_hi_khz": p_if["hi3"] / 1e3, "if_db2": abs(p_if["db2"]), "flat_db": lm.value(lims, "if_flatness_db"),
        "out_msps": rate_today, "stream_ceil": ceil, "fir_khz": cap["if_edges"]["2rx"]["fir_3db_hz"] / 1e3,
        "tx_req": tv("tx_power_dbm"), "tx_mw": 10 ** (tv("tx_power_dbm") / 10), "tx_typ": f"{tx_typ_dbm:.2f}",
        "tx_margin": tx_typ_dbm - tv("tx_power_dbm"), "tx_corners": corners,
        "nf_gain": nf["as_built_ltc2292"] - nf["ideal_ltc2292"],
        "stop_mhz": lm.value(lims, "alias_stopband_edge_hz") / 1e6, "rej": lm.value(lims, "alias_rejection_db"),
        "ism_in_mhz": cap["regulatory"]["sweeps"]["target"]["inside_ism_hz"] / 1e6,
        "speed": tv("platform_speed_ms"), "qty": tv("board_quantity"), "tol": tv("supply_tolerance_pct"),
        "v_lo": tv("supply_nominal_v") * (1 - tv("supply_tolerance_pct") / 100),
        "v_hi": tv("supply_nominal_v") * (1 + tv("supply_tolerance_pct") / 100),
        "i_goal": tv("supply_current_goal_a"), "i_rep": tv("supply_current_report_a"), "w": w_mm, "h": h_mm,
        "max_range_m": tv("max_range_m"), "antenna_gain_dbi": tv("antenna_gain_dbi"),
        "tx_rx_isolation_db": tv("tx_rx_isolation_db"), "chirp_duration_s_ms": tv("chirp_duration_s") * 1e3,
    }
    values.update(P["constants"])
    T = Text(values)

    # ---- tables
    write("requirements.csv", ["REQ", "Requirement", "Kind", "Value", "Status", "Verified by"],
          [[r[0], r[1], r[2], r[3], r[5], r[6]] for r in reqs.values()])
    rows = []
    for k, p in design.items():
        m = re.match(r"(REQ-\d\d)", p.get("note", ""))
        d = p.get("date", "")
        if p.get("reconfirmed"):
            d += f" (reconfirmed {p['reconfirmed']})"
        rows.append([k, m.group(1) if m else "", pre(p) + num(p["value"], 10), p["unit"], p["status"], d])
    write("design_values.csv", ["Parameter", "REQ", "Value", "Unit", "Status", "Date"], rows)
    perf = [[k, num(p["value"], 10), p["unit"], p["status"], p.get("settles", "")] for k, p in ts.get("performance", {}).items()]
    write("open_values.csv", ["Parameter", "Placeholder", "Unit", "Status", "What settles it"], perf)
    closed = [[e["name"], e["req"], num(e["value"]), num(e["value_goal"]), e["unit"],
               e["status"] + (f" {e['date']}" if e["status"] == "set" else ""), ", ".join(e["verifies"])]
              for i, e in lims.items() if e["status"] != "open"]
    write("limits.csv", ["Limit", "REQ", "Value", "Goal", "Unit", "Status", "Verified by"], closed)
    opened = [[e["name"], e["req"], e["settles"], ", ".join(e["verifies"])] for i, e in lims.items() if e["status"] == "open"]
    write("limits_open.csv", ["Limit", "REQ", "What settles it", "Verified by"], opened)

    left = [[T(a), T(b), T(c)] for a, b, c in P["left_open"]]
    write("left_open.csv", ["What", "Why it is yours", "Today"], left)

    sheet_tables = {}
    for grp in P["sheet_groups"]:
        trs = []
        for bid in grp["rows"]:
            r = bp[bid]
            val, unit, cond, status = r[2], r[3], r[4], r[5]
            low = val.lower()
            pill = "Estimate" if "ESTIMATE" in val else ("Open" if low.startswith("open") else status.capitalize())
            text = P["sheet_values"].get(bid) or (val if low.startswith("open") else f"{val} {unit}")
            trs.append([P["sheet_labels"][bid], clean(text), "-" if cond == "n/a" else cond, pill])
        write(f"sheet_{grp['key']}.csv", ["Parameter", "Value", "Condition", "Status"], trs)
        sheet_tables[grp["key"]] = trs

    fnd = {}
    fm = P["findings"]
    for f in fs:
        imp = "closed" if f["status"] == "closed" else fm[f["id"]]["impact"]
        if f["status"] == "closed" and fm[f["id"]]["impact"] != "closed":
            die(f"plain.yaml: {f['id']} is closed in the register, so its impact must be closed")
        if f["status"] != "closed" and imp == "closed":
            die(f"plain.yaml: {f['id']} is not closed in the register")
        where = P["closed_where"] if imp == "closed" else words_of(DIRECTIVE.findall(f["answered_by"]), dw)
        fnd.setdefault(imp, []).append([fm[f["id"]]["line"], P["impact_labels"][imp], where or "the final design review"])
    likely_rows, possible_rows = fnd.get("likely", []), fnd.get("possible", [])
    other_rows = fnd.get("firmware", []) + fnd.get("record", []) + fnd.get("closed", [])
    fh = ["Finding", "Board impact", "Where it is closed"]
    write("findings_likely.csv", fh, likely_rows)
    write("findings_possible.csv", fh, possible_rows)
    write("findings_other.csv", fh, other_rows)
    open_rows = [[T(a), b, T(c)] for a, b, c in P["open_items"]]
    write("open_items.csv", ["Open item", "Owner", "What it needs"], open_rows)

    n_open = sum(f["status"] != "closed" for f in fs)   # open, confirmed and corrected rows still wait for a decision
    sev = Counter(f["severity"] for f in fs if f["status"] != "closed")
    closed_ids = [f["id"] for f in fs if f["status"] == "closed"]
    gaps = [P["requirements"][k]["title"] for k in P["requirements"] if P["requirements"][k]["today"] == "Gap"]
    n_today = Counter(v["today"] for v in P["requirements"].values())
    n_set = sum(p["status"] == "set" for p in design.values())
    facts = {
        "target_set": NAME, "n_req": len(reqs), "n_design": len(design), "n_set": n_set,
        "n_open_perf": len(perf), "n_limits": len(lims), "n_limits_closed": len(closed),
        "n_limits_open": sum(e["status"] == "open" for e in lims.values()),
        "n_limits_set": sum(e["status"] == "set" for e in lims.values()),
        "n_bp": len(bp), "n_findings": len(fs), "n_findings_open": n_open, "n_findings_closed": len(fs) - n_open,
        "closed_ids": ", ".join(closed_ids), "n_sev_b": sev["B"], "n_sev_c": sev["C"],
        "n_board_likely": len(fnd.get("likely", [])), "n_board_possible": len(fnd.get("possible", [])),
        "n_gaps": n_today["Gap"], "n_unchecked": n_today["Not checked yet"],
        "res_m": round(tg.range_resolution_m(ts), 4), "n_open_items": len(open_items),
        "range_per_ms": round(values["range_per_ms"], 1), "prf_any_beam": round(values["prf"]),
        "stretch_msps": out_rate_goal, "stretch_mbs": stream_goal, "if_hi_khz": f"{values['if_hi_khz']:.0f}",
        "speed": f"{tv('platform_speed_ms'):g}", "out_msps": f"{rate_today:g}", "stream_ceil": f"{ceil:.2f}", "tx_margin": f"{values['tx_margin']:.2f}",
    }

    # ---- the deck
    sec_title = {s["key"]: s["title"] for s in P["sections"]}
    kcols = {"col_x": [0.3, 0.85, 6.55, 8.55, 10.35], "col_w": [0.45, 5.65, 1.95, 1.75, 2.85]}
    heads = ["#", "Requirement", "Kind", "Board today", "Checked by"]
    by_sec = {}
    for rid, r in P["requirements"].items():
        by_sec.setdefault(r["section"], []).append((rid, r))

    def outline_rows(keys):
        rows_ = []
        for k in keys:
            rows_.append({"section": sec_title[k]})
            for rid, r in by_sec[k]:
                ck = T(r["checked"])
                rows_.append({"n": r["n"], "title": T(r["title"]), "why": T(r["why"]), "boards": r["kind"], "change": r["today"],
                              "bought": {"text": ck, "small": r["ids"]}})
        return rows_

    slides = [
        {"layout": "title", "title": "Requirements for the FMCW3 2-RX radar board",
         "subtitle": P["prepared_by"], "subtitle_pt": 22},
        purpose_slide(P, T),
        bottom_line_slide(P, T),
        {"layout": "outline", "title": "Requirements (1 of 2): functional requirements", "heads": heads, **kcols,
         "rows": outline_rows(["radar"]), "row_h": 0.68, "sources": SOURCES_OUTLINE},
        {"layout": "outline", "title": "Requirements (2 of 2): environment, build, firmware", "heads": heads, **kcols,
         "rows": outline_rows(["env", "build", "fw"]), "row_h": 0.62, "sources": SOURCES_OUTLINE},
    ]
    # backup slides go after "How to reproduce", behind a divider (the user, 2026-12-08)
    backup = [{"layout": "table", "title": "Not in this document: the link budget and the chirp", "table": "left_open.csv",
               "widths": [3.7, 5.6, 3.3], "size": 12, "max_h": 5.2,
               "note": "The radar is specified by its IF band, not by range or antennas, so these stay yours to design. "
                       "The placeholders are only read by older analyses.",
               "sources": "analysis/targets/default.yaml (performance group); docs/requirements.md (not specified here)"}]
    for s in P["slides"]:
        if s.get("backup"):
            backup.append({"layout": "figure", "title": T(s["title"]), "figure": f"{s['figure']}.png", "width": 7.2,
                           "bullets": [T(b) for b in s["bullets"]], "sources": s["sources"]})
            continue
        if s["id"] == "trade":
            hot = [i for i, r in enumerate(trade_rows) if "required" in r[0]]
            nums = " and ".join(str(P["requirements"][q]["n"]) for q in s["reqs"])
            ttl = T(s["title"])
            slides.append({"layout": "figure_table", "title": f"Requirements {nums}: {ttl[0].lower()}{ttl[1:]}", "figure": "if_trade.png",
                           "head": ["IF maximum", "Ramp time at least", "Repetition rate", "Widest beam", "Sample rate", "Host stream"],
                           "rows": trade_rows, "highlight": hot, "widths": s["widths"], "caption": T(s["caption"]),
                           "sources": s["sources"]})
            continue
        if s.get("layout") == "figure":
            slides.append({"layout": "figure", "title": T(s["title"]), "figure": f"{s['figure']}.png", "width": 7.2,
                           "bullets": [T(b) for b in s["bullets"]], "sources": s["sources"]})
            continue
        nums = [P["requirements"][q]["n"] for q in s["reqs"]]
        sl = {"layout": "summary", "title": T(s["title"]), "pills": s["pills"],
              "tag": "Requirement " + " and ".join(str(n) for n in nums),
              "rows": [[a, T(b)] for a, b in s["rows"]], "size": 12, "sources": s["sources"]}
        if s.get("val_w"):
            sl["val_w"] = s["val_w"]
        else:
            sl.update({"val_w": 4.35, "fig_h": 4.95})
        if s.get("figure"):
            sl["figure"] = f"{s['figure']}.png"
            sl["caption"] = T(s["caption"])
        slides.append(sl)

    sheet_note = ("Provisional: seeded from the capability brief and the RF level model at the typical case. Each analysis "
                  "verifies its rows at 0 and 70 C. Estimate: from the 2026-12-03 review, no model behind it. Open: the named analysis settles it.")
    for grp in P["sheet_groups"]:
        sheet_n = P["requirements"]["REQ-11"]["n"]
        slides.append({"layout": "table", "title": f"Requirement {sheet_n}: {grp['short']} parameters", "table": f"sheet_{grp['key']}.csv",
                       "widths": [3.9, 5.0, 2.4, 1.3], "size": 12, "max_h": 4.6, "note": sheet_note,
                       "fill": {3: SHEET_FILL}, "sources": "docs/board-parameters.md (rows " + ", ".join(grp["rows"]) + ")"})
    fsrc = "docs/findings.md (rendered from analysis/30_requirements/findings_register.yaml)"
    fw = [6.3, 2.0, 4.3]
    slides.append({"layout": "table", "title": "Findings likely to change the board", "table": "findings_likely.csv",
                   "widths": fw, "size": 12.5, "max_h": 5.0, "fill": {1: IMPACT_FILL},
                   "note": f"The register has {len(fs)} findings: {n_open} open, {len(fs) - n_open} closed by the LTC2292 "
                           "decision of 2026-12-03. These are the ones with a part, value or layout change on the table.",
                   "sources": fsrc})
    slides.append({"layout": "table", "title": "Findings that may change the board", "table": "findings_possible.csv",
                   "widths": fw, "size": 12, "max_h": 5.0, "fill": {1: IMPACT_FILL},
                   "note": "Each needs its analysis first; the change follows only if the analysis confirms the finding.",
                   "sources": fsrc})
    slides.append({"layout": "table", "title": "Findings for firmware, tests and the record", "table": "findings_other.csv",
                   "widths": fw, "size": 12, "max_h": 5.0, "fill": {1: IMPACT_FILL},
                   "note": "None of these changes the board by itself; the closed ones were settled by the LTC2292 decision.",
                   "sources": fsrc})
    slides.append({"layout": "table", "title": "Risks and actions: open items and who owns them", "table": "open_items.csv",
                   "widths": [4.6, 1.3, 6.7], "size": 12, "max_h": 5.2, "fill": {1: OWNER_FILL},
                   "sources": "docs/requirements.md (open items); analysis/30_requirements/findings_register.yaml"})
    slides.append({"layout": "bullet", "title": "Backup", "bullets": [
        "Background that is not part of the requirements: what this document leaves to you, the IF chain on the board, and how to "
        "rebuild this deck."]})
    slides += backup
    slides.append({"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/30_requirements",
         "why": "Writes the tables, charts and board images, then reports/30_requirements.pdf, .pptx and _ppt.pdf. About a minute; no simulator."},
        {"n": 2, "head": "Check the limits against the requirements", "cmd": "./run uv run python tools/limits.py --table",
         "why": "Recomputes every limit from the target set and fails when limits.yaml is stale."},
        {"n": 3, "head": "Redraw the capability charts, render the findings", "cmd": "./run uv run python analysis/30_requirements/capability.py",
         "why": "Then render_findings.py rewrites docs/findings.md from the register. Runbook: analysis/30_requirements/README.md."},
    ], "sources": "analysis/30_requirements/README.md; MANUAL.md; tests/test_limits.py; tests/test_findings.py; tests/test_requirements_deck.py"})
    deck = {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "standard": "design-review",
            "methods": "none: the requirements are agreed, not evaluated; each analysis deck carries its own methods",
            "slides": slides}
    (HERE / "deck.yaml").write_text("# Written by figures.py from plain.yaml and the records; edit those, not this file.\n"
                                    + yaml.safe_dump(deck, sort_keys=False, width=200, allow_unicode=True))

    # ---- the report text (writeup.md names these facts)
    out_rows = []
    for rid, r in P["requirements"].items():
        out_rows.append([str(r["n"]), rid, T(r["title"]), r["kind"], r["today"], f"{T(r['checked'])} ({r['ids']})"])
    out_rows.sort(key=lambda x: int(x[0]))
    facts["t_outline"] = md_table(["#", "Req", "Requirement", "Kind", "Board today", "Checked by"], out_rows, [0.4, 1.2, 4, 2, 1.6, 3.2])
    facts["t_left_open"] = md_table(["What", "Why it is yours", "Today"], left, [3, 5, 3])
    items = []
    for s in P["slides"]:
        items.append(f"## {T(s['title'])}\n")
        if s["id"] == "trade":
            items.append(T(s["caption"]) + "\n")
            items.append(md_table(["IF maximum", "Ramp time at least", "Repetition rate", "Widest beam", "Sample rate", "Host stream"], trade_rows) + "\n")
            items.append("![Shortest ramp for each IF limit](build/if_trade.png){width=85%}\n")
        else:
            if s.get("layout") == "figure":
                items.append("\n".join(f"- {T(b)}" for b in s["bullets"]) + "\n")
            else:
                items.append("\n".join(f"- **{a}.** {T(b)}" for a, b in s["rows"]) + "\n")
            if s.get("figure"):
                items.append(f"![{T(s['caption'])}](build/{s['figure']}.png){{width=80%}}\n")
        items.append(f"*Sources:* {clean(s['sources'])}\n")
    facts["items_md"] = "\n".join(items)
    for grp in P["sheet_groups"]:
        facts[f"t_sheet_{grp['key']}"] = md_table(["Parameter", "Value", "Condition", "Status"], sheet_tables[grp["key"]], [4, 5, 2.4, 1.3])
    facts["t_findings_likely"] = md_table(fh, likely_rows, [6.5, 2.2, 3.7])
    facts["t_findings_possible"] = md_table(fh, possible_rows, [6.5, 2.2, 3.7])
    facts["t_findings_other"] = md_table(fh, other_rows, [6.5, 2.2, 3.7])
    facts["t_open_items"] = md_table(["Open item", "Owner", "What it needs"], open_rows, [4.5, 1.2, 6.5])
    (BUILD / "facts.json").write_text(json.dumps(facts, indent=1) + "\n")
    (BUILD / "plain_values.json").write_text(json.dumps({k: v for k, v in values.items()}, indent=1, default=str) + "\n")


if __name__ == "__main__":
    main()
