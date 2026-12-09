# Design-review decks: the standard every report deck follows

The user, 2026-12-08, after reviewing decks 13, 14, 17, 18 and 30: every report deck must work as
the deck of a design review. A reviewer who has not read the analysis should, in the first three
slides, know what was reviewed, what the answer is and what they are asked to decide; the rest of
the deck is the evidence, ordered by importance. `analysis/30_requirements` is the reference
implementation. The checks marked (test) are enforced by `tests/test_deck_standard.py` on every
deck that sets `standard: design-review` in its `deck.yaml`.

## Order of the deck

1. **Title.** What was reviewed and the board ("2-RX board") in the title; the subtitle is only
   "Prepared by: David Hunt", directly above the lab lines of the template, with no description
   or record date (the user, 2026-12-08, on deck 13; test). No directive ids, no "Rev A" unless
   the board revision is meant.
2. **Purpose and decisions needed** (one slide). Two short blocks: what this review covers (and
   what it does not, in one line), and the decisions asked of the reviewer, numbered, each one
   line with the recommendation. If nothing is asked, say so.
3. **Bottom line** (one slide, at most two). One row per item checked (requirement, change, route,
   check): the item in words, its status pill, the margin or key number, and where the evidence is
   (slide number). The status vocabulary is the same in every deck:
   **Meets** (green), **Marginal** (amber, inside 3 dB or 10 % of a limit), **Gap / Fails** (red),
   **Not checked yet** (grey), **Decision needed** (blue), **Information** (no limit applies).
4. **How it was checked** (one slide): the method in three boxes or a block diagram, and the
   conditions (temperature, supply, corners). Only what a reviewer needs to trust the numbers.
5. **Item slides**, most important first: every Gap, Marginal and Decision-needed item gets its
   own slide; items that simply meet go together in one table slide ("The rest meets its limits").
   Each item slide has:
   - an assertion title that states the result, not the topic: "TX power meets 24.4 dBm by only
     0.03 dB", not "Level table: TX path" (test: no title starting with "Level table", "Route",
     "Table", "Outline" outside the outline slides);
   - a tag chip naming what it traces to ("Requirement 4", "Change 3"), and the status pill;
   - on the left a key-value table: Finding / Why it matters / Evidence (the number, limit and
     margin) / Options / Recommendation / Status (the only place for dates);
   - on the right one figure: the board image with the part highlighted, the schematic crop, or
     one chart with the limit drawn on it.
6. **Risks and actions** (one slide): every open item with an owner (You / Analysis / Firmware /
   Layout), what closes it and by when (a gate: before order, before layout, bring-up).
7. **Methods**, after a divider slide titled "Methods" (the user, 2026-12-08, on deck 31: "a
   slide (or multiple) for each evaluation that was performed ... this would help to explain the
   how for the analysis", in the manner of deck 13's slide per part). One group of slides per
   evaluation (each model, simulation or audit the analysis ran), every slide of the group tagged
   "Method N" with the evaluation named in words. A group has, in this order:
   - **What was done** (the `summary` layout with a `figure`): left, a key-value table:
     Question (what the evaluation answers) / Method (equations, simulation or audit, with the
     tool) / Parts included (refdes and part in words) / Inputs (netlist, datasheets, targets) /
     Conditions (the corners: temperature, supply, tolerance) / Limits of the model (what it
     cannot show); right, a picture of the parts included: the KiCad schematic crop with those
     parts highlighted (or the board image for a board-level model such as the thermal one).
   - **The model** (when a circuit was simulated or a calculation has structure): the diagram of
     the simulated circuit, drawn from the committed netlist or `.asc` with each model part labelled
     with the refdes it stands for, or a block diagram of the calculation (inputs, equations,
     outputs) with the values used. A plain equation chain may sit in the What-was-done slide.
   - **Results**: the evaluation's own charts and numbers against their limits, typical and worst
     case, with a one-line reading under each chart. A result already shown on an item slide is
     referenced ("slide 7"), not drawn again, unless the method view adds something (waveforms,
     sweeps).
   - **How to run it and view the results** (the `steps` layout): the command that reruns this
     evaluation alone, where its outputs land, how to open them (the JSON or CSV, the figure, the
     LTspice GUI through `tools/sim_gui_ltspice.sh` for a simulated circuit), and the test that
     checks its headline number. Commands and paths are allowed here (the Methods section is not
     held to the no-identifier rule).
   A deck with no evaluation of its own
   (a parts deck, the requirements deck) sets `methods: none` with the reason, and reference decks
   are exempt (test).
8. **Backup**, after a divider slide titled "Backup": full tables, per-line data, "How to
   reproduce" for the whole deck. Anything a reviewer only needs on request goes here.

## Writing rules

- Words, not identifiers, in titles and body: no directive ids, parameter names (`if_max_hz`),
  file paths, LCSC numbers or UTC timestamps (test). Ids, paths and part numbers go in the Sources
  line or in a Backup table.
- One idea per slide. A cell holds one sentence; a table on a main slide has at most 12 rows
  (test) and text no smaller than 12 pt (test); longer tables go to Backup.
- Numbers carry their unit and are not quoted more finely than their uncertainty; a margin is
  given with its limit ("0.03 dB above the 24.4 dBm requirement").
- Dates only in a Status row or a footnote; a stock number carries the day of the check, the time
  only in Backup.
- Only the current board and the current requirements: shelved boards and superseded targets are
  one Backup slide at most. Requirement numbers are those of `docs/requirements.md`.
- Repetitive items are aggregated: ten lines with the same finding ("DigiKey has no second
  source") are one row with a count, not ten slides.
- No fixed slide limit for now (the user, 2026-12-08: "I'm also okay expanding it as needed for
  now so that you can provide sufficient depth in these analysis presentations"; this replaces
  the 30-slide cap). Depth goes where the evidence needs it, but the order above still holds: the
  first three slides carry the answer, item slides are ordered by importance, and side material
  stays in Methods or Backup.
- Reference decks (the parts decks 13 and 14, the user 2026-12-08: "I wanted information on each
  part/decision so that I could remind myself of everything") set `reference: true` in
  deck.yaml: they keep one slide per part or decision, are not aggregated and have no slide limit.
  They still open on purpose and decisions and the bottom line, order the item slides by
  importance (decisions and risks first) and end on risks and actions.
- The user may edit the built `.pptx` by hand. Before a rebuild, copy it to `reports/temp/` and
  fold the edits into the source (plain text files and generators), so the next build keeps them.
