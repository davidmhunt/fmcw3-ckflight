#!/usr/bin/env python3
"""Writes `analysis/bringup/cards.yaml` from `sim/survey.json` (the groups of rows per card, the texts with their number templates).

    ./run uv run python analysis/bringup/gen_cards.py           # write cards.yaml
    ./run uv run python analysis/bringup/gen_cards.py --check   # fail if cards.yaml differs, or if a coverage.yaml row is on no card

`cards.yaml` is generated, never edited by hand; `run.py` runs this after the survey and checks it with `--check`. Every number in a card text is a
`{row: id.field}` template read from the survey by cardkit; nothing is typed here but words.
"""
from __future__ import annotations

import json
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
d = json.loads((HERE / "sim" / "survey.json").read_text())
rows = d["rows"]
CLS_ORDER = ["rail", "supply", "enable", "power_good", "reset", "clock", "config"]
CLS_NAME = {"rail": "rails", "supply": "supply nets", "enable": "enables", "power_good": "power-good", "reset": "resets", "clock": "clocks", "config": "configuration"}
b01 = [k for k in rows if k.startswith("bru01_") and not rows[k].get("tp_row")]     # a net's row and the companion rows of its conditions (net_of) follow each other
def _net_of(k): return rows[k].get("net") or rows[k].get("net_of", k)
tp01 = sorted(k for k in rows if rows[k].get("tp_row"))
def _cls(k): return rows[k].get("cls") or rows[rows[k]["companion_of"]].get("cls") if rows[k].get("companion_of") else rows[k].get("cls")
b01.sort(key=lambda k: (CLS_ORDER.index(_cls(k)) if _cls(k) in CLS_ORDER else 99, _net_of(k), k))
cond01 = sorted((k for k in b01 if rows[k].get("companion_of")), key=lambda k: (rows[k]["finding"], rows[k]["net_of"], k))      # the rows of the conditions, grouped by finding
b01 = [k for k in b01 if not rows[k].get("companion_of")]
def chunks(l, n):
    k = -(-len(l) // n); size = -(-len(l) // k)
    return [l[i:i + size] for i in range(0, len(l), size)]
NEXT = {
 "BU1": "BU1 (C): test point and ground pad per rail in the layout pass (the user's).",
 "BU2": "BU2 (C): zero-ohm link or test pad in the layout pass, or probe the IC leg (the user's).",
 "BU3": "BU3 (C): re-run the survey after Update PCB (Step 6).",
 "BU4": "BU4 (B): the as-built ramp is not a judged state; sequencing owns the ratings (P24, SQ5 B; P38, P39 A).",
 "BU5": "BU5 (B): sequencing judges the open-breaks state, or the user moves the breaks.",
 "BU6": "BU6 (B): sequencing judges the two single-side states, or the user chooses again.",
 "BU7": "BU7 (B): the user decides whether to run the partial stages S1 to S5.",
 "BU8": "BU8 (C): power and digital_io publish the missing values, or read the datasheet.",
 "BU9": "BU9 (B): u.FL taps at the points the user needs, in the layout pass.",
 "BU10": "BU10 (C): name the point and instrument in each finding, then add pads.",
}
def rns(ids, none="No finding on this row: the reading point is within reach, nothing to change."):
    out = {}
    for r in ids:
        f = rows[r].get("finding")
        out[r] = NEXT[f] if f else none
    return out
def first_access(ids):
    return next((r for r in ids if rows[r].get("access")), ids[0])
cards = []
ch = chunks(b01, 7)
N = len(ch)
for i, ids in enumerate(ch, 1):
    cl = [c for c in CLS_ORDER if any(_cls(r) == c for r in ids)]
    cname = ", ".join(CLS_NAME[c] for c in cl) + (" and the parts with no geometry" if "bru01_no_geometry" in ids else "")
    fr = first_access(ids)
    cards.append({
      "id": f"bru01_{i:02d}", "kind": "survey", "short": f"BRU-01: Access {i}/{N}",
      "title": f"BRU-01: Probe Access, {cname} ({i} of {N})",
      "question": "Which pad of the board file reaches each net of this group, is it an outer-layer passive or through-hole pad rather than an IC leg, and is a ground pad within the screening distance of {row: %s.limit}?" % fr,
      "model": "models/access.py: nets from the live netlist by class; pads and ground pads from kicad/fmcw3.kicad_pcb, read only; PLAN.md Rule 9 and section 5.",
      "rows": ids,
      "visual": {"type": "image", "file": f"build/fig/bru01_{i:02d}.png"},
      "visual_note": "Board file, top view: every pad grey; each net of the card marked at the pad that reaches it (green passive or through-hole, amber IC pad only, red ground pad beyond the screening distance) with its nearest ground pad (blue square).",
      "equations": [r"d = \min_g |p - p_g| \le d_{\mathrm{reach}}"],
      "changes": "The first net of the group (%s) is probed at a pad with its nearest ground pad {row: %s.typ:.2f} mm away, against the screening distance, {row: %s.limit}, of this analysis (PLAN.md Rule 9 gives none; the user sets it). A row without a finding has a pad within reach; a row with one names it, and a rail is flagged because the board file has no dedicated test point at all." % (rows[fr].get("net", fr), fr, fr),
      "next_step": "Rows carry their own next step; the fixes are layout choices and stay the user's.",
      "row_next_steps": rns(ids),
    })
cch = chunks(cond01, 7)
for ci, cids in enumerate(cch, 1):
    cards.append({
      "id": f"bru01_c_{ci:02d}", "kind": "survey", "short": f"BRU-01: Conditions {ci}/{len(cch)}",
      "title": f"BRU-01: Why a Net Is Flagged, Passive Pad, Board Against Schematic and Plan Rule ({ci} of {len(cch)})",
      "question": "For each net the cards above flag for its probe access, which condition fails: no passive, header or test pad on an outer layer, a board file that joins other pads to the net than the schematic, or a probe the plan forbids?",
      "model": "models/access.py: the pads of kicad/fmcw3.kicad_pcb (read only) on each net against the pads the netlist lists on it, and the access rule of this analysis; PLAN.md section 5.",
      "rows": cids,
      "visual": {"type": "image", "file": f"build/fig/bru01_c_{ci:02d}.png"},
      "visual_note": "Board file, top view: each net of the card at its probe pad (green passive or through-hole, amber IC pad only, red no pad), as on the access cards.",
      "equations": [r"n_{\mathrm{passive}} \ge 1,\quad n_{\mathrm{differ}} = 0"],
      "changes": "Each row states one condition on its own limit, so its status is the one the limit gives: {row: %s.typ:.0f} %s on the first net, against a limit of {row: %s.limit}. The net's own row, with its probe pad and ground pad, is on the access cards." % (cids[0], rows[cids[0]]["unit"], cids[0]),
      "next_step": "Rows carry their own next step; the fixes are layout choices and stay the user's.",
      "row_next_steps": rns(cids),
    })
tch = chunks(tp01, 7)
for ti, tids in enumerate(tch, 1):
    cards.append({
      "id": f"bru01_tp_{ti:02d}", "kind": "survey", "short": f"BRU-01: Rule 9 TP {ti}/{len(tch)}",
      "title": f"BRU-01: PLAN.md Rule 9, a Dedicated Test Point on Each Rail ({ti} of {len(tch)})",
      "question": "Does the board file hold a dedicated test point, with a ground pad nearby, on each rail of power.yaml, as PLAN.md Rule 9 requires?",
      "model": "models/access.py: the rails of power.yaml rail_setpoints against the test-point footprints (reference TP or a TestPoint footprint) of kicad/fmcw3.kicad_pcb, read only; the pad each rail is probed at today is the row of the rail on the cards above.",
      "rows": tids,
      "visual": {"type": "image", "file": f"build/fig/bru01_tp_{ti:02d}.png"},
      "visual_note": "Board file, top view: the pad each rail of the card is probed at today (red: no dedicated test point there, as Rule 9 asks for one), with its nearest ground pad (blue square).",
      "equations": [r"n_{\mathrm{TP}} \ge 1 \ \mathrm{per\ rail}"],
      "changes": "Each rail row reads {row: %s.typ:.0f} dedicated test points against at least one; the rails are probed at passive or header pads today, so the row is out of range by Rule 9 and carries BU1 (C). The position and the footprint of a test point are the user's, in the layout pass." % tids[0],
      "next_step": "BU1 (C): one test point and one ground pad per rail in the layout pass (the user's).",
      "row_next_steps": rns(tids),
    })
OPT_NAME = {"a": "one break per FPGA rail output", "b": "one break between the RF/PA supply and the digital side", "c": "no breaks, a current-limited bench supply only"}
OPT_TITLE = {"a": "One Break per FPGA Rail Output", "b": "One Break Between the RF/PA Supply and the Digital Side", "c": "No Breaks, a Current-Limited Bench Supply Only"}
OPT_FINDING = {"a": "BU5", "b": "BU6", "c": "BU4"}
for oid in "abc":
    rid = f"bru02_option_{oid}"
    cards.append({
      "id": rid, "kind": "survey", "short": f"BRU-02: Option ({oid})",
      "title": f"BRU-02: Rail-Isolation Option ({oid}), {OPT_TITLE[oid]}",
      "question": "Which regulators and parts does this option touch, which stages does it allow, which powered states does it create, and has sequencing judged each of them safe when entering, sitting in and leaving it?",
      "model": "models/isolation.py (the option from PLAN.md section 5, parts from the netlist, loads from power.yaml) and models/states.py (each powered state matched to a sequencing.yaml safe_powered_states state; only the all-open and the all-closed states of the FPGA breaks are created). The three options are stated with the same fields; none is recommended.",
      "rows": [rid],
      "visual": {"type": "image", "file": f"build/fig/{rid}.png"},
      "visual_note": "The option on the board file: regulators it touches boxed, break locations marked (red cross), and under the board the powered states it creates with the verdict of sequencing. Break positions are the part the option names; the layout pass sets where each part sits.",
      "equations": [r"s_{\mathrm{not\ safe}} = 100\,\frac{n_{\mathrm{states}} - n_{\mathrm{safe}}}{n_{\mathrm{states}}}"],
      "changes": "Option (%s) creates states of which {row: %s.typ:.0f} %% are not judged safe by sequencing (entering, sitting in or leaving them), against a limit of none (%s). The three options are stated with the same detail and none is recommended: the choice is the user's (PLAN.md section 7)." % (oid, rid, OPT_FINDING[oid]),
      "next_step": "The user chooses the option; sequencing may be asked to judge the states each creates.",
      "row_next_steps": rns([rid]),
    })
st = [f"bru03_stage_s{i}" for i in range(7)]
cur = [f"bru03_current_s{i}" for i in range(7)]
cards.append({
  "id": "bru03_ladder", "kind": "survey", "short": "BRU-03: Stage ladder",
  "title": "BRU-03: The Staged First Power-Up, Which Stages Sequencing Judges Safe to Enter, Sit in and Leave",
  "question": "In which order do the rails come up in the staged first power-up, and does sequencing judge each stage safe when entering it, sitting in it and leaving it by a 12 V removal?",
  "model": "models/stages.py and models/states.py: the stage order and the verdicts of entering, sitting and leaving each stage from sequencing.yaml safe_powered_states (judged_from); a stage is safe only if all three are safe. Every value names its hand-over field in docs/bringup-procedure.md.",
  "rows": st,
  "visual": {"type": "image", "file": "build/fig/bru03_ladder.png"},
  "visual_note": "One line per stage: the rails it adds and the verdict of entering, sitting in and leaving it (green safe, amber not screened, red unsafe, grey no such phase).",
  "equations": [r"s_{k} = 100\,\frac{n_{\mathrm{phases\ not\ safe},k}}{n_{\mathrm{phases},k}}"],
  "changes": "Share of the phases of each stage that sequencing does not judge safe: S1 {row: bru03_stage_s1.typ:.0f} %, S2 {row: bru03_stage_s2.typ:.0f} %, S3 {row: bru03_stage_s3.typ:.0f} %, S4 {row: bru03_stage_s4.typ:.0f} %, S5 {row: bru03_stage_s5.typ:.0f} %, S6 {row: bru03_stage_s6.typ:.0f} %; S0 has nothing connected ({row: bru03_stage_s0.typ:.0f} %). Turning the bench supply off from a stage is itself judged by sequencing (leaving).",
  "next_step": "BU7 (B): the user decides whether to run the partial stages S1 to S5; BU4 (B): the as-built ramp S6 is not a judged state.",
  "row_next_steps": rns(st),
})
cards.append({
  "id": "bru03_current", "kind": "survey", "short": "BRU-03: Stage current",
  "title": "BRU-03: 12 V Current Limit of Each Stage of the Staged First Power-Up",
  "question": "What 12 V current limit does each stage get from the published maxima, and does it stay under the 12 V input current goal of power.yaml?",
  "model": "models/stages.py: the limit of a stage is the sum of the power.yaml rail_load_current maxima it connects (loads on the 12 V node and the regulator inputs the stage runs from it); power.yaml publishes per rail, not per partly powered board (BU8).",
  "rows": cur,
  "visual": {"type": "image", "file": "build/fig/bru03_current.png"},
  "visual_note": "Top: the limit and the typical current of each stage. Bottom: the board file, each regulator named by the first stage that brings its rail up, with the probe pads of the stage rails (orange).",
  "equations": [r"I_{\mathrm{limit},k} = \sum_{j \in \mathrm{stage}\ k} I_{\max,j}"],
  "changes": "The limit of S6 is {row: bru03_current_s6.worst:.3f} A against the published 12 V input current goal, {row: bru03_current_s6.limit}; the limit of every stage is an upper bound, since power.yaml publishes loads per rail and not per partly powered board (BU8).",
  "next_step": "BU8 (C): per-stage current figures from power.",
  "row_next_steps": rns(cur, "No finding on this row: the limit is under the published goal."),
})
oth = ["bru03_clock_u6_clk0", "bru03_clock_u6_clk1", "bru03_clock_u6_clk2", "bru03_clock_y2", "bru03_signals", "bru03_gaps"]
cards.append({
  "id": "bru03_clocks", "kind": "survey", "short": "BRU-03: Clocks and gaps",
  "title": "BRU-03: Clock Probe Levels, Enable and Reset Polarity, and the Values No Hand-Over Publishes",
  "question": "Which clock frequencies and probe levels does the procedure read, which enable, reset and power-good signals does it set, and which values are in no hand-over?",
  "model": "models/stages.py reading clocks.yaml clock_frequencies and probe_levels, digital_io.yaml enable_reset_pg_polarity and the stage rows; a value no hand-over publishes is listed as a gap, never computed.",
  "rows": oth,
  "visual": {"type": "image", "file": "build/fig/bru03_clocks.png"},
  "visual_note": "Board file: the clock sources Y1, Y2 and U6 and the probe pad of every clock net, coloured by the access survey.",
  "equations": [r"f_{\mathrm{probe}} = f_{\mathrm{clocks}}"],
  "changes": "Y2 is read at {row: bru03_clock_y2.typ:.0f} MHz and the three outputs of U6 as listed; {row: bru03_signals.typ:.0f} signals carry a published polarity. The procedure needs {row: bru03_gaps.typ:.0f} values no hand-over publishes (BU8), so it states them as gaps.",
  "next_step": "BU8 (C): power asks for a per-stage current and digital_io for the polarity of the regulator enable and power-good nets.",
  "row_next_steps": rns(oth),
})
rf = [k for k in rows if k.startswith("bru04_rf_")]
rch = chunks(rf, 7)
for i, ids in enumerate(rch, 1):
    fr = ids[0]
    cards.append({
      "id": f"bru04_rf_{i:02d}", "kind": "survey", "short": f"BRU-04: RF access {i}/{len(rch)}",
      "title": f"BRU-04: RF Reading Points of the TX, LO and Receive Chains, Connectors and Missing u.FL Taps ({i} of {len(rch)})",
      "question": "Which points of the RF chains does a bench reading need, does the board file hold a connector at each, and where is a u.FL tap missing?",
      "model": "models/bench.py: the single-ended RF nets of rf_nets.yaml that touch a powered IC, the connector footprints of the board file (SMA only, no u.FL), and the findings that name each net; PLAN.md section 5 allows RF access by u.FL taps only.",
      "rows": ids,
      "visual": {"type": "image", "file": f"build/fig/bru04_rf_{i:02d}.png"},
      "visual_note": "Top: the chains in order (green: connector on the board file today, red cross: no u.FL tap), the points of this card emphasised. Bottom: the same points on the board file.",
      "equations": [r"n_{\mathrm{taps\ missing}} = n_{\mathrm{points}} - n_{\mathrm{connectors}}"],
      "changes": "A row reads {row: %s.typ:.0f} tap missing when the point has no connector on the board file; the board has 3 connector footprints (P1, P2, U15) and no u.FL footprint, and the balanced nets are read at the single-ended net before the balun (BU9)." % fr,
      "next_step": "BU9 (B): the user chooses the points and the footprint of each tap in the layout pass.",
      "row_next_steps": rns(ids, "No finding on this row: informational."),
    })
ms = [k for k in rows if k.startswith("bru04_meas_") and not rows[k].get("companion_of")]
scr = [k for k in rows if k.startswith("bru04_meas_") and rows[k].get("companion_of")]
mch = chunks(ms, 7)
for i, ids in enumerate(mch, 1):
    own = ids
    fids = ", ".join(k.removeprefix("bru04_meas_").upper() for k in own)
    cards.append({
      "id": f"bru04_meas_{i:02d}", "kind": "survey", "short": f"BRU-04: Bench {i}/{len(mch)}",
      "title": f"BRU-04: Bench Measurements the Open Findings Ask For, {fids} ({i} of {len(mch)})",
      "question": "For each open finding that asks for a bench measurement, which nets does it name, and does the board give access to them today?",
      "model": "models/bench.py reading the open findings of spec/findings.yaml (answered_by and options text), matched to the nets of the access survey (BRU-01) and the RF reading points.",
      "rows": ids,
      "visual": {"type": "image", "file": f"build/fig/bru04_meas_{i:02d}.png"},
      "visual_note": "Board file: the nets the findings of this card name, green where the board gives access today and red where it does not; a finding that names no net is listed under the picture.",
      "equations": [r"n_{\mathrm{without}} = n_{\mathrm{named}} - n_{\mathrm{access}}"],
      "changes": "A row counts the nets its finding names that the board gives no access to; {row: %s.typ:.0f} for %s. A finding that names no net or instrument is left for the user to state at its disposition (BU10)." % (own[0], own[0].removeprefix("bru04_meas_").upper()),
      "next_step": "BU9 and BU10: name the measurement point and instrument in each finding, then add the pads in the layout pass (the user's).",
      "row_next_steps": rns(ids, "No finding on this row."),
    })
sch = chunks(scr, 7)
for i, ids in enumerate(sch, 1):
    fids = ", ".join(rows[k]["finding_id"] for k in ids)
    cards.append({
      "id": f"bru04_meas_s_{i:02d}", "kind": "survey", "short": f"BRU-04: Not stated {i}/{len(sch)}",
      "title": f"BRU-04: Bench Measurements That Name No Net the Survey Can Screen, {fids} ({i} of {len(sch)})",
      "question": "Which open findings ask for a bench measurement but name no net the access survey can read, so the measurement point is not stated?",
      "model": "models/bench.py reading the open findings of spec/findings.yaml (answered_by and options text); the nets a finding names are matched to the access survey (BRU-01) and the RF reading points, and a finding with none is listed here.",
      "rows": ids,
      "visual": {"type": "image", "file": f"build/fig/bru04_meas_s_{i:02d}.png"},
      "visual_note": "Board file: the nets these findings name, where any; a finding that names no net is listed under the picture.",
      "equations": [r"n_{\mathrm{screened}} \ge 1"],
      "changes": "Each row counts the nets its finding names that the survey could screen: {row: %s.typ:.0f} for %s, against a minimum of {row: %s.limit}. The measurement row of each finding is on the cards above (BU10 or BU9)." % (ids[0], rows[ids[0]]["finding_id"], ids[0]),
      "next_step": "BU9 and BU10: name the measurement point and instrument in each finding, then add the pads in the layout pass (the user's).",
      "row_next_steps": rns(ids, "No finding on this row."),
    })
# short names of the rows with a long text, for the attention table (it must fit one slide)
SHORT = {r: f"{rows[r]['net']} test point" for r in rows if rows[r].get("tp_row")}
SUFFIX = {"_passive": "passive pad", "_boarddiff": "board vs schematic", "_rule": "forbidden probe", "_screened": "net not stated"}
for _r, _row in rows.items():
    if _row.get("companion_of"):
        _suf = next(k for k in SUFFIX if _r.endswith(k))
        SHORT[_r] = f"{_row['net_of']} {SUFFIX[_suf]}" if "net_of" in _row else f"Bench {_row['finding_id']} {SUFFIX[_suf]}"
SHORT.update({f"bru03_stage_s{i}": f"Stage S{i} safety" for i in range(7)})
doc = {
 "analysis": "analysis/bringup", "title": "2-RX Bring-Up: Test Access, Isolation Options, the Staged First Power-Up and RF Access",
 "subtitle": "Prepared by: David Hunt", "slice_only": False, "board": "kicad",
 "names": ["12 V", "0 V", "5 V", "10 V", "5V", "10V", "12V"],
 "summary": "Breadth screen of what the board file gives a bench engineer on the first board: a probe pad for every rail, enable, power-good, clock, reset and configuration net (BRU-01), the three rail-isolation options side by side with the powered states each creates (BRU-02), the staged first power-up generated from the power, sequencing, clocks and digital_io hand-overs (BRU-03), and the RF access and bench measurements the open findings ask for (BRU-04). docs/bringup-procedure.md is generated from the same survey.",
 "context": {
   "in_scope": "Every rail, enable, power-good, clock, reset and configuration net of the live netlist; the three isolation options of PLAN.md section 5; the staged power-up from the sequencing hand-over; the RF reading points and the open findings that ask for a bench measurement.",
   "out_of_scope": "Choosing an isolation option, placing test points or u.FL taps, any change under kicad/, the verify_on_bringup checklist and finding dispositions (Step 5), and the procedure with final reference designators (Step 6).",
   "conditions": ["The board file is opened read-only; the screening distance of a ground pad is this analysis's criterion, not a rule of PLAN.md.",
                   "A state sequencing has not judged is never assumed safe; a value no hand-over publishes is a gap, not a computed number."],
 },
 "short_labels": {"bru01_net_u30c_io_l3p_t0_dqs_pudc_b_14": "Config PUDC_B net (U30C)", **SHORT},
 "cards": cards,
}
class D(yaml.SafeDumper):
    def ignore_aliases(self, data): return True
hdr = "# Bringup cards (brd-12): BRU-01 to BRU-04. Rendered exclusively through tools/cardkit/ (PLAN.md Rule 10).\n# Numbers come from sim/survey.json through templates; the board pictures come from diagrams.py (build/fig, gitignored).\n"
text = hdr + yaml.dump(doc, Dumper=D, sort_keys=False, width=200, allow_unicode=True)
on_cards = {r for c in cards for r in c["rows"]}
cov_rows = {r["id"] for r in yaml.safe_load((HERE / "coverage.yaml").read_text())["rows"]}
missing = sorted(cov_rows - on_cards)
if "--check" in sys.argv:
    if missing:
        print("coverage rows on no card:", ", ".join(missing), file=sys.stderr)
        sys.exit(1)
    if (HERE / "cards.yaml").read_text() != text:
        print("cards.yaml differs from gen_cards.py output", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)
(HERE / "cards.yaml").write_text(text)
print(len(cards), "cards;", len(missing), "coverage rows on no card")
