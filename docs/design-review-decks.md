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
7. **Backup**, after a divider slide titled "Backup": full tables, per-line data, methods,
   "How to reproduce". Anything a reviewer only needs on request goes here.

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
- At most 30 slides before Backup (test); Backup is not limited.
- Reference decks (the parts decks 13 and 14, the user 2026-12-08: "I wanted information on each
  part/decision so that I could remind myself of everything") set `reference: true` in
  deck.yaml: they keep one slide per part or decision, are not aggregated and have no slide limit.
  They still open on purpose and decisions and the bottom line, order the item slides by
  importance (decisions and risks first) and end on risks and actions.
- The user may edit the built `.pptx` by hand. Before a rebuild, copy it to `reports/temp/` and
  fold the edits into the source (plain text files and generators), so the next build keeps them.
