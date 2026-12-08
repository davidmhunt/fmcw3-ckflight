"""Tables, facts and deck.yaml for the requirements report (spec-01 step 6).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the
target set). Reads docs/requirements.md (the requirement table and the open items), docs/board-parameters.md
(the parameter sheet), analysis/targets/NAME.yaml through tools/targets.py, analysis/targets/limits.yaml
through tools/limits.py, and the findings register. Writes build/*.csv, build/facts.json and deck.yaml.
Nothing is typed by hand into the report except the commentary.

The capability charts come from capability.py: for the default set the committed files in capability/ are
used as they are; for another set capability.py is run into build/cap/ (so the committed files do not move).
"""
import csv
import importlib.util
import json
import os
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILD = HERE / "build"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(HERE))
import limits as lm  # noqa: E402
import render_findings as rf  # noqa: E402
import targets as tg  # noqa: E402

NAME = os.environ.get("FMCW_TARGETS", "default")
REQ_MD = REPO / "docs" / "requirements.md"
BP_MD = REPO / "docs" / "board-parameters.md"
DIRECTIVE = re.compile(r"\b(spec-01|ana-0\d|lay-0\d|par-\d\d)\b")


def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def clean(s):
    return str(s).replace("`", "").replace("**", "").strip()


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


def num(x, nd=6):
    return "" if x is None else f"{x:,.{nd}g}"


def pre(p):
    return {"min": ">= ", "max": "<= "}.get(p.get("bound"), "")


def capability_dir(ts_name):
    """Where the capability figures of this target set are: the committed folder for the default set."""
    if ts_name == "default":
        return "analysis/30_requirements/capability/"
    spec = importlib.util.spec_from_file_location("cap30", HERE / "capability.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cap30"] = mod
    spec.loader.exec_module(mod)
    mod.run(ts_name, BUILD / "cap")
    return "cap/"


def main():
    BUILD.mkdir(exist_ok=True)
    ts = tg.load(NAME)
    lims = lm.load(NAME)
    fig = capability_dir(NAME)
    design = ts["design"]

    # ---- requirements (REQ table of docs/requirements.md) and its open items
    reqs = md_rows(REQ_MD, "REQ-")
    assert len(reqs) == 12, "docs/requirements.md should carry REQ-01 to REQ-12"
    write("requirements.csv", ["REQ", "Requirement", "Kind", "Value", "Status", "Verified by"],
          [[r[0], r[1], r[2], r[3], r[5], r[6]] for r in reqs])
    open_items = md_bullets(REQ_MD, "Open items")

    # ---- the design values and the user's open items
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

    # ---- the IF-limit trade (what each IF limit costs for the 2 km use case)
    f_if = [1e6, tg.value(ts, "if_max_hz"), tg.value(ts, "if_max_stretch_hz"), 5e6]
    tag = {f_if[1]: " (required)", f_if[2]: " (goal)"}
    trade = []
    for f in f_if:
        x = lm.if_trade(ts, f)
        trade.append([f"{f / 1e6:g} MHz{tag.get(f, '')}", f"{x['t_s'] * 1e3:.2f} ms", f"{x['prf_hz']:.0f} Hz",
                      "any" if x["any_beam"] else f"{x['beam_deg']:.0f} degrees",
                      f"{x['fs_actual_hz'] / 1e6:.3g} MSPS", f"{x['stream_mbyte_s']:.3g} MB/s"])
    write("if_trade.csv", ["IF maximum", "Ramp time at least", "Repetition rate", "Widest beam", "Sample rate", "Host stream"], trade)

    # ---- derived and set limits, and the open ones
    closed = [[i, e["req"], num(e["value"]), num(e["value_goal"]), e["unit"],
               e["status"] + (f" {e['date']}" if e["status"] == "set" else ""), ", ".join(e["verifies"])]
              for i, e in lims.items() if e["status"] != "open"]
    write("limits.csv", ["Limit", "REQ", "Value", "Goal", "Unit", "Status", "Verified by"], closed)
    opened = [[i, e["req"], e["settles"], ", ".join(e["verifies"])] for i, e in lims.items() if e["status"] == "open"]
    write("limits_open.csv", ["Limit", "REQ", "What settles it", "Verified by"], opened)

    # ---- the board parameter sheet (provisional values)
    bp = md_rows(BP_MD, "BP-")
    write("board_parameters.csv", ["ID", "Parameter", "Value", "Unit", "Status", "Verified by"],
          [[r[0], r[1], r[2], r[3], r[5], r[7]] for r in bp])

    # ---- findings
    fs = rf.load()
    n_open = sum(f["status"] == "open" for f in fs)
    by_dir = OrderedDict()
    for f in fs:
        if f["status"] != "open":
            continue
        for d in sorted(set(DIRECTIVE.findall(f["answered_by"]))):
            by_dir.setdefault(d, []).append(f["id"])
    write("findings_by_directive.csv", ["Directive", "Open findings", "Which"],
          [[d, len(ids), ", ".join(ids)] for d, ids in sorted(by_dir.items())])
    new = [f for f in fs if re.match(r"N\d", f["id"])]
    write("findings_new.csv", ["ID", "Sev", "What", "Answered by"],
          [[f["id"], f["severity"], f["what"], ", ".join(sorted(set(DIRECTIVE.findall(f["answered_by"]))))] for f in new])
    sev = Counter(f["severity"] for f in fs if f["status"] == "open")
    closed_ids = [f["id"] for f in fs if f["status"] == "closed"]

    n_set = sum(p["status"] == "set" for p in design.values())
    n_open_lim = sum(e["status"] == "open" for e in lims.values())
    facts = {
        "target_set": NAME, "n_req": len(reqs), "n_design": len(design), "n_set": n_set,
        "n_derived_values": sum(p["status"] == "derived" for p in design.values()),
        "n_open_perf": len(perf), "n_limits": len(lims), "n_limits_closed": len(closed), "n_limits_open": n_open_lim,
        "n_limits_set": sum(e["status"] == "set" for e in lims.values()),
        "n_bp": len(bp), "n_findings": len(fs), "n_findings_open": n_open, "n_findings_closed": len(fs) - n_open,
        "closed_ids": ", ".join(closed_ids), "n_sev_b": sev["B"], "n_sev_c": sev["C"], "n_new": len(new),
        "res_m": round(tg.range_resolution_m(ts), 4),
        "stretch_msps": lm.value(lims, "output_rate_hz", True) / 1e6, "stretch_mbs": lm.value(lims, "host_stream_min_mbyte_s", True),
        "range_per_ms": round(lm.value(lims, "range_per_ms_at_if_max_m"), 1),
        "range_per_ms_goal": round(lm.value(lims, "range_per_ms_at_if_max_m", True), 1),
        "prf_any_beam": round(lm.value(lims, "prf_min_any_beam_hz")),
        "n_open_items": len(open_items),
    }
    (BUILD / "facts.json").write_text(json.dumps(facts, indent=1) + "\n")
    f = facts

    src_req = "docs/requirements.md; analysis/targets/default.yaml; runs/spec-01/notes.md (the user's answers, 2026-12-08)"
    src_lim = "analysis/targets/limits.yaml via tools/limits.py (each limit recomputed from the target set)"
    src_cap = "analysis/30_requirements/capability.py; capability/*.csv and capability.json"
    slides = [
        {"layout": "title", "title": "Requirements and capabilities of the radar board",
         "subtitle": f"spec-01: set with the user on 2026-12-08, 2-RX board only. {f['n_req']} requirements, "
                     f"{f['n_limits']} derived limits, {f['n_findings']} findings", "subtitle_pt": 22},
        {"layout": "table", "title": "The requirements, REQ-01 to REQ-12", "table": "requirements.csv",
         "widths": [0.8, 2.3, 1.8, 4.1, 1.5, 2.1], "size": 10.5, "max_h": 5.4,
         "note": "Every value is the user's, with its date, or marked derived or open. 2-RX board only: the 1-RX is shelved.",
         "sources": src_req},
        {"layout": "bullet", "title": "Result at a glance", "bullets": [
            f"{f['n_req']} requirements numbered, each with a value, a reason, a board and a verifying directive; {f['n_set']} of {f['n_design']} design values are set by the user, none is assumed.",
            f"The IF band decides the chirp: 20 kHz to 2 MHz (goal 3 MHz) gives {f['range_per_ms']:g} m of range per millisecond of ramp at 300 MHz ({f['range_per_ms_goal']:g} m for the goal), resolution {f['res_m']:g} m.",
            f"Sampling follows: 5 MSPS and 20 MB/s; the 3 MHz goal takes {f['stretch_msps']:g} MSPS and {f['stretch_mbs']:g} MB/s (integer decimation of the 40 MSPS clock).",
            f"{f['n_limits']} limits derived in one file: {f['n_limits_closed']} have a value ({f['n_limits_set']} of them allowances the user set), {f['n_limits_open']} stay open until the user's link budget or chirp settles them.",
            f"The board parameter sheet ({f['n_bp']} rows, provisional) is what the board gives the link budget; ana-09 verifies it at 0 and 70 C.",
            f"{f['n_findings']} findings: {f['n_findings_open']} open, {f['n_findings_closed']} closed by the LTC2292 decision of 2026-12-03 ({f['closed_ids']}).",
        ], "sources": "docs/requirements.md; docs/board-parameters.md; docs/findings.md; analysis/targets/limits.yaml"},
        {"layout": "table", "title": "Design values of the target set", "table": "design_values.csv",
         "widths": [3.3, 0.9, 2.2, 0.9, 1.2, 4.1], "size": 10, "max_h": 5.4,
         "note": "analysis/targets/default.yaml. Bounds are printed as >= and <=; range resolution is derived from the bandwidth, not set.",
         "sources": "analysis/targets/default.yaml via tools/targets.py"},
        {"layout": "table", "title": "Left open: the user's link budget and chirp", "table": "open_values.csv",
         "widths": [2.2, 1.3, 0.8, 0.8, 7.5], "size": 11,
         "note": "The old values are placeholders that earlier analyses read, not requirements. The parameter sheet reports what the board gives against each.",
         "sources": "analysis/targets/default.yaml (performance group)"},
        {"layout": "figure", "title": "IF limit trade: what each limit costs", "figure": fig + "if_max_trade.png",
         "bullets": [f"Use case behind the limits (not a requirement): 2 km, 300 MHz, 10 us gap, {tg.value(ts, 'platform_speed_ms'):g} m/s. A higher IF limit allows a shorter ramp, so a higher repetition rate and a wider beam, at the cost of sample rate and stream.",
                     "The user chose 2 MHz as the requirement and 3 MHz as the goal; the chirp itself stays the user's design."],
         "sources": src_cap},
        {"layout": "table", "title": "IF limit trade, the numbers", "table": "if_trade.csv",
         "widths": [2.4, 2.2, 2.0, 2.0, 2.0, 2.0], "size": 12,
         "note": "Sample rates are integer decimations of the 40 MSPS clock (2.5 x the IF maximum, rounded up to 40/N): 8 MSPS and 32 MB/s for the 3 MHz goal.",
         "sources": "tools/limits.py if_trade; analysis/30_requirements/capability/if_max_trade.csv"},
        {"layout": "figure", "title": "IF response against the IF band", "figure": fig + "if_response.png",
         "bullets": ["As built the analog IF is -3 dB at 879 kHz and the decimator is high-pass only: it does not meet 20 kHz to 2 MHz (finding N3, REQ-11 asks for the band-limited filter).",
                     "Marked: the REQ-03 band, the 3 MHz goal and the Nyquist of the REQ-04 rate."], "sources": src_cap},
        {"layout": "figure", "title": "Range window of the IF band, by chirp", "figure": fig + "range_window.png",
         "bullets": ["Green: the range the REQ-03 band passes for each ramp time and bandwidth; blue: the as-built window (0.4 to 1 MHz nominal, modelled -3 dB inside).",
                     f"A ramp of T reaches {f['range_per_ms']:g} m x (T / 1 ms) at 300 MHz and 2 MHz."], "sources": src_cap},
        {"layout": "figure", "title": "Beat frequency against range", "figure": fig + "beat_vs_range.png",
         "bullets": ["Beat = 2 R B / (c T). The REQ-03 limits (2 MHz, goal 3 MHz, 20 kHz) are drawn as lines; the as-built corners are the thinner ones."],
         "sources": src_cap},
        {"layout": "figure_pair", "title": "Resolution and velocity", "figures": [fig + "range_resolution.png", fig + "velocity.png"],
         "bullets": [f"300 MHz gives {f['res_m']:g} m (c / 2B; a window function widens it). At {tg.value(ts, 'platform_speed_ms'):g} m/s the repetition rate must be at least {f['prf_any_beam']} Hz for any beam (REQ-09)."],
         "sources": src_cap},
        {"layout": "figure", "title": "Receive noise floor, as built and band-limited", "figure": fig + "noise_floor.png",
         "bullets": ["The band-limited decimation filter (REQ-11) is worth about 8 dB on the 2-RX. The dashed line is the review's ESTIMATE for phase noise on the TX leakage, not a model result."],
         "sources": src_cap},
        {"layout": "figure", "title": "Range against antenna gain (illustration)", "figure": fig + "max_range.png",
         "bullets": ["Not a requirement: range and antennas are the user's link budget. TX power is the REQ-05 value; the detection SNR is rf-01's 13 dB assumption."],
         "sources": src_cap},
        {"layout": "figure", "title": "Band against the 5.725 to 5.875 GHz allocation", "figure": fig + "ism_band.png",
         "bullets": ["150 of the 300 MHz of 5.60 to 5.90 GHz lie inside the allocation. Arithmetic only: the regulatory position is the user's (analysis/30_requirements/regulatory.md quotes the texts)."],
         "sources": src_cap},
        {"layout": "table", "title": "Derived limits with a value", "table": "limits.csv",
         "widths": [3.2, 0.8, 1.4, 1.4, 1.0, 1.6, 3.2], "size": 10, "max_h": 5.4,
         "note": "Set: the user confirmed the allowance on 2026-12-08 (alias rejection 0.5 dB, flatness +/-1 dB). Goal: the 3 MHz stretch or the -40 / 85 C ambient.",
         "sources": src_lim},
        {"layout": "table", "title": "Limits left open, and what settles them", "table": "limits_open.csv",
         "widths": [2.8, 0.8, 7.0, 2.0], "size": 10.5, "max_h": 5.4,
         "note": "The board parameter sheet reports each of these instead of a guessed limit.", "sources": src_lim},
        {"layout": "table", "title": "Board parameter sheet (provisional)", "table": "board_parameters.csv",
         "widths": [0.7, 4.7, 3.0, 1.3, 1.1, 1.8], "size": 10, "max_h": 5.4,
         "note": "Seeded from the capability brief and the rf-01 level model, typical case, no temperature. ESTIMATE rows come from the 2026-12-03 review. ana-09 closes the sheet at 0 and 70 C.",
         "sources": "docs/board-parameters.md"},
        {"layout": "table", "title": "Findings by the directive that answers them", "table": "findings_by_directive.csv",
         "widths": [1.8, 1.8, 9.0], "size": 12,
         "note": f"{f['n_findings']} findings: {f['n_findings_open']} open ({f['n_sev_b']} severity B, {f['n_sev_c']} C), {f['n_findings_closed']} closed by the LTC2292 decision of 2026-12-03 ({f['closed_ids']}).",
         "sources": "docs/findings.md (rendered from analysis/30_requirements/findings_register.yaml)"},
        {"layout": "table", "title": f"New findings N1 to N{f['n_new']}", "table": "findings_new.csv",
         "widths": [0.6, 0.6, 8.6, 2.8], "size": 10.5, "max_h": 5.4,
         "note": "From the capability brief (N1 to N3, N7) and the 1-RX power-sequencing fixes to carry to the 2-RX (N4 to N6).",
         "sources": "docs/findings.md"},
        {"layout": "decisions", "title": "Open items", "bullets": open_items, "sources": "docs/requirements.md (Open items)"},
        {"layout": "steps", "title": "How to reproduce", "steps": [
            {"n": 1, "head": "Rebuild the capability charts", "cmd": "./run uv run python analysis/30_requirements/capability.py",
             "why": "About ten seconds, no simulator. --targets NAME draws them for another set into build/NAME/."},
            {"n": 2, "head": "Check the limits against the requirements", "cmd": "./run uv run python tools/limits.py --table",
             "why": "Recomputes every limit from the target set and fails when limits.yaml is stale."},
            {"n": 3, "head": "Render the findings and rebuild this report", "cmd": "./run tools/build_report.py analysis/30_requirements",
             "why": "render_findings.py rewrites docs/findings.md from the register; the build writes the report, the deck and its PDF."},
        ], "sources": "analysis/30_requirements/README.md; MANUAL.md; tests/test_limits.py; tests/test_findings.py"},
    ]
    deck = {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "slides": slides}
    (HERE / "deck.yaml").write_text("# Written by figures.py; edit figures.py, not this file.\n"
                                    + yaml.safe_dump(deck, sort_keys=False, width=200, allow_unicode=True))


if __name__ == "__main__":
    main()
