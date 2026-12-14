# Design-review decks: the standard every report deck follows

The user, 2026-12-08, after reviewing decks 13, 14, 17, 18 and 30: every report deck must work as
the deck of a design review. A reviewer who has not read the analysis should, in the first three
slides, know what was reviewed, what the answer is and what they are asked to decide; the rest of
the deck is the evidence, ordered by importance. `analysis/30_requirements` is the reference
implementation. The checks marked (test) are enforced by `tests/test_deck_standard.py` on every
deck that sets `standard: design-review` in its `deck.yaml`.

## Order of the deck

**Methods first** (the user, 2026-12-08: "let's put methods in front of decisions so that we can
clearly define what analyses were done and then go over the decisions from there"). An analysis
deck runs in this order, and where the numbered items below say otherwise this paragraph holds:

1. Title.
2. Purpose: what the review covers and what it does not, and the evaluations performed as a
   numbered list in words (they are the Methods groups). No decisions on this slide.
3. **Survey** (the user, 2026-12-12, after the audit of analyses 31 to 35: "each analysis should
   evaluate the board in its entirety first ... and then do a deep dive of specific concerns that
   come from that"; test). Built by `tools/deckkit.py` from the folder's `coverage.yaml`
   (`tools/coverage.py` checks it against the netlist), right after the purpose and before
   anything else:
   - **"Survey: what was looked at"** (one slide): the subject in words, the count of parts and nets
     of the netlist and of rows, the rows counted by method (simulated, behavioural, calculated,
     datasheet, not evaluated) and by status, what was excluded and why (each reason with its
     count), and how many rows are flagged.
   - **"Survey: each item and its result"** (as many table slides as needed, six rows each): one
     row per item or group of like items: the refdes or nets, what it is, the method, typical and
     worst with its corner, the limit or reference, the margin, the status.
   - **"What the survey flags"**: each flagged row (worst-case margin under 3 dB or 10 %, out of
     range, not evaluated or no runnable model, uncertainty larger than the margin), why, and the
     deep dive it leads to ("Method N: name, slide K"; a finding id goes in the Sources line).
   The deep dives are the Methods groups: each names the survey row it comes from. A draft
   `coverage.yaml` (`survey: draft`) leaves the section out while it is being written; the decks
   built before the rule are listed in `SURVEY_PENDING` of the test until their survey lands.
4. How it was checked, the system picture and the corners (item 4).
5. A divider "Methods", then one group per evaluation (item 7). Every slide of a group carries
   the tag "Method N: name", the name one or two words ("Method 3: Regulators", "Method 6: Hot
   plug"; the user, 2026-12-08), and the same name is used on the Purpose slide.
6. A divider "Results and decisions", then the bottom line (item 3), the decision table
   (item 2), the item slides (item 5; "How obtained" names the method by its tag) and Risks and
   actions (item 6).
7. Backup (item 8).

A deck with no evaluation of its own (`methods: none`, the reference decks) keeps the purpose and
decisions on slide 2 and the bottom line on slide 3 (test).

1. **Title.** What was reviewed and the board ("2-RX board") in the title; the subtitle is only
   "Prepared by: David Hunt", directly above the lab lines of the template, with no description
   or record date (the user, 2026-12-08, on deck 13; test). No directive ids, no "Rev A" unless
   the board revision is meant.
2. **Purpose and decisions needed** (one slide). Two short blocks: what this review covers (and
   what it does not, in one line), and the decisions asked of the reviewer, numbered, each one
   line with the recommendation. If nothing is asked, say so. Each decision is then one row of
   a decision table (its own slide when there are more than three): the question as one that can
   be answered yes or no or by picking an option / the options, each with its cost and its
   consequence (parts, layout, schedule, what stays at risk) / the recommendation / needed by
   (a gate) / the evidence slide. Something that only waits for data is not a decision: it goes
   to Risks and actions.
3. **Bottom line** (one slide, at most two). One row per item checked (requirement, change, route,
   check): the item in words, its status pill, the margin or key number, and where the evidence is
   (slide number). The status vocabulary is the same in every deck:
   **Meets** (green), **Marginal** (amber, inside 3 dB or 10 % of a limit), **Gap / Fails** (red),
   **Not checked yet** (grey), **Decision needed** (blue), **Information** (no limit applies).
   One more pair exists for a comparison with a reference that is not a limit (a floor the user has not
   yet turned into a criterion): **Above reference floor** (orange) and **Below reference floor** (blue-grey), and a third word,
   **At reference floor** (yellow), when the worst margin is inside the stated uncertainty of the model (the sign is not known).
   Against a minimum-type reference the wrong side is below it, so the words name that side: **Below reference minimum**
   (orange), **Above reference minimum** (blue-grey), **At reference minimum** (yellow);
   such a check is never a Gap or a Meets, and the bottom line counts it apart. No other status words are
   used anywhere in the deck. Rows that share a root cause are one row
   with its dependents listed under it, worst first, and each row says the consequence in a few
   words (what stops working, or what is at risk). The key number is one the analysis stands
   behind: the limit that is crossed first, or the quantity needed to meet it.
4. **How it was checked** (one slide): the method in three boxes or a block diagram, and the
   conditions (temperature, supply, corners). Only what a reviewer needs to trust the numbers.
   Two slides always follow it (audit of 2026-12-08):
   - **The system picture**: the subsystem as one diagram (the power tree with each rail, its
     source and its load current; the RF chain with its levels; the clock tree), drawn from the
     netlist, with every Gap, Marginal and Decision-needed item numbered on it where it sits.
   For a timing analysis (sequencing, the clock, digital timing) the system picture is the
   chain of enables and events and, with it, a timing diagram with the limits drawn.
   - **The corners**: a table of every varied parameter, its range and source, and which
     combination forms the worst case; and the anchor the model was compared with (the upstream
     board on hardware, an evaluation-board figure, a limiting case) and how close it came.
5. **Item slides**, most important first: every Gap, Marginal and Decision-needed item gets its
   own slide; items that simply meet go together in one table slide ("The rest meets its limits").
   Each item slide has:
   - an assertion title that states the result, not the topic: "TX power meets 24.4 dBm by only
     0.03 dB", not "Level table: TX path" (test: no title starting with "Level table", "Route",
     "Table", "Outline" outside the outline slides);
   - a tag chip naming what it traces to ("Requirement 4", "Change 3"), and the status pill;
   - on the left a key-value table: Finding / Why it matters (the consequence for the radar, not
     the mechanism) / Result (typical; worst over tolerance and supply; worst with temperature) /
     Limit (with its source in words) / Margin / How obtained (one line, and the Methods slide
     number) / Options (each with its cost) / Recommendation / Status (the only place for dates);
   - a part is named with its role the first time on a slide ("U22, the 5 V regulator of the
     PA"), and a requirement tag is followed by the requirement in words;
   - the Limit row states the limit's type: absolute maximum, recommended operating range, a
     latch-up or short-circuit test figure, or a recommendation (audit of ana-02: a latch-up
     immunity figure was used as a continuous rating);
   - when the margin is smaller than the model's uncertainty, the uncertainty is shown beside it
     and the status follows from it: Marginal covers a result within the uncertainty on either
     side of the limit;
   - a slide that proposes a fix shows what is left at every condition checked and says whether
     the fix closes the item;
   - one status per slide: a slide marked Meets holds no Gap row, and an item whose
     recommendation is to wait for data is Not checked yet or Decision needed, not Gap;
   - a Decision-needed item shows what changes with each option (the result against the option
     or the parameter, in the chart or a small table);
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

## How decks are built

A deck is not laid out by hand (ana-13). Each analysis writes `analysis/NN_name/review.yaml`: the
title, purpose, evaluations (Methods), system picture, corners, anchors, checks, decisions, risks and
backup, in words and fact references (`{name}`; a number that is not a fact is refused), and
`coverage.yaml`, the survey (`tools/coverage.py --help` gives its schema; the row text follows the
same number rule). Its
`figures.py` keeps only the facts, the charts and the tables. `tools/deckkit.py` lays the slides out
in the order above, derives every status from the numbers and each check's stated rule, resolves
slide references (`@@key@@`) and writes `deck.yaml` and `build/sources.csv`;
`tools/build_report.py analysis/NN_name --deck-only` renders it. To change a check, edit its entry
in `review.yaml` (or the fact behind it), rebuild with `--deck-only`, and build the PDF once at the
end. `tools/new_analysis.py NN name` scaffolds the folder with every section commented. The
31_power and 32_sequencing decks were built before the kit and stay as built.

## Writing rules

- Words, not identifiers, in titles and body: no directive ids, parameter names (`if_max_hz`),
  file paths, LCSC numbers or UTC timestamps (test). Ids, paths and part numbers go in the Sources
  line or in a Backup table.
- One idea per slide. A cell holds one sentence; a table on a main slide has at most 12 rows
  (test) and text no smaller than 12 pt (test); longer tables go to Backup.
- Numbers carry their unit and are not quoted more finely than their uncertainty; a margin is
  given with its limit ("0.03 dB above the 24.4 dBm requirement"). The same quantity is the same
  number on every slide: each comes from one fact of the analysis data, never typed twice, and
  where two slides differ (with and without a load, two supply voltages) the condition is named
  beside each.
- A result outside its model's range of validity is not shown as a number in a title, the bottom
  line or a chart; the valid quantity is shown instead (the cooling needed, not a junction
  temperature of 324 C).
- Charts: the limit drawn and labelled, the failing item highlighted, every category labelled, no
  note printed over an axis or another label, text no smaller than the slide body, and a one-line
  reading under the chart.
- Comparisons with earlier analyses, superseded results and change records go to one Backup
  slide; the main deck states today's result.
- A slide reference in the bottom line points to the slide of that item (the build fills the
  number from the slide's key, never typed).
- No finding ids ("P13"), "the review", "on file" or "the sheet" in the body: say what it is
  ("the 100 mA assumed for the header"). Ids go in the Sources line.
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

## The coming format: evidence cards

Analyses will move from `review.yaml` + `writeup.md` + `deck.yaml` to one `cards.yaml` per analysis, rendered by `tools/cardkit/`
(`tools/render_cards.py`) into an HTML audit page, a deck (+PDF), a Markdown report (+PDF) and an audit JSON. Its standard is the
evidence card: question, diagram or table, what was run, the result with its verdict arithmetic and what would change it, with every
number taken from data and stale or cut-off output an error in `--check`. The specification is [`cardkit.md`](cardkit.md). This
document still governs every existing deck until its analysis is migrated; the order above (purpose, survey, decisions, evidence by
importance) is kept by the card decks as well.
