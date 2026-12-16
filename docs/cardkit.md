# Cardkit: the evidence-card report and deck

`tools/cardkit/` renders one declarative manifest per Pillar 3 engineering analysis, `cards.yaml`, into four outputs: an HTML audit page, a PowerPoint
deck (and its PDF), a Markdown report (and its PDF) and an audit JSON. Under `PLAN.md` Rule 10, every engineering analysis under `analysis/<domain>/`
renders exclusively through `tools/cardkit/`; `tools/build_report.py` builds only the two Pillar 2 operational parts decks under
`parts/reports/{decisions,availability}/`. The command reference is in `MANUAL.md`; this
document is the specification. The tests are `tests/test_cardkit.py`.

## 1. Design goals

1. **One source of truth per analysis.** An analysis authors its engineering outputs (`coverage.yaml`, `sim/*.json`, `.cir`, `.asc`,
   `.raw`, a thin plot-only `plots.py` where a chart needs more than the built-in kinds) and **one** manifest, `cards.yaml`. No
   second hand-written report or deck source.
2. **Four outputs from the same manifest.**
   - *HTML audit page* (`<name>.html`): sidebar navigation with status dots, refdes and keyword search, status and "flagged only"
     filters, datasheet citations that open at the page (`datasheets/manifest.yaml`, `#page=N`), copy buttons on rerun commands,
     collapsible corner tables and netlists, print CSS.
   - *PowerPoint deck* (`<name>.pptx`, and `<name>_ppt.pdf` exported by LibreOffice) on `tools/templates/CPSL@Duke_Template.pptx`
     through `tools/deck_template.py`: title, scope and system context, survey overview, decisions, budget tables, two slides per
     card (what was checked; result and verdict), proposed changes, conclusions.
   - *Markdown report* (`<name>.md`, and `<name>.pdf`): scope, decisions, proposed changes, survey table, one section per card
     with the verdict arithmetic, budget and corner tables, datasheet references, findings and rerun commands.
   - *Audit JSON* (`<name>.audit.json`): every covered row with values, margin, status and flags, every card, each chart's marked
     values, the decisions and changes, the validation errors and the typed-number warnings, so an agent can audit an analysis
     in one read.
3. **No subsystem knowledge in the kit.** Circuits (`asc`), equations (`formula`), KiCad crops (`kicad`), pictures (`image`) and
   tables (`table`) are visuals; charts are drawn from data. The three examples (power, sequencing, RF chain) use no custom Python.
4. **Numbers come from data, never from the author's hand** (section 5), and **what is stale or cut off is an error**, not a quiet
   defect in the output (sections 6 and 7).

## 2. Layout

| Path | Responsibility |
|---|---|
| `tools/render_cards.py` | The command; `tools/cardkit/cli.py` holds the flags, the PDF builds and the exit code. |
| `tools/cardkit/schema.py` | Loads `cards.yaml` and the analysis's `coverage.yaml` (`tools/coverage.py`), resolves the templates, the datasheets and the findings register, builds the verdict arithmetic, validates, writes the audit summary. |
| `tools/cardkit/expr.py`, `numbers.py` | The whitelisted `{expr:}` evaluator; the typed-number rule and the `literal:` warnings. |
| `tools/cardkit/charts.py`, `ltraw.py` | Built-in charts (waveform, bars, bode, xy); the binary LTspice `.raw` reader and the hash check against the `.cir`. |
| `tools/cardkit/emfig.py` | Field-solver figures (`type: em`): structure picture and S-parameter response drawn from primitives the domain supplies. |
| `tools/cardkit/visuals.py`, `board.py` | `.asc` circuit drawing with roles from the data; the refdes of the board, read headless. |
| `tools/cardkit/checks.py` | The stale-data checks (freshness record, `.raw` against `.cir`, figure age). |
| `tools/cardkit/render_html.py`, `render_pptx.py`, `render_md.py` | The three renderers. |
| `tools/cardkit/examples/{31_power,32_sequencing,33_rf_chain}/cards.yaml` | Slices of three analyses; the test fixtures. |

## 3. `cards.yaml`

```yaml
analysis: analysis/NN_name            # default: the folder of cards.yaml
title: "Human-readable title"
subtitle: "Prepared by: David Hunt"
slice_only: false                     # false: every coverage.yaml row must be on a card
corners_source: "sim/survey.json#corners"
board: kicad                          # project whose refdes colour the circuits (default kicad/)
names: ["12 V", "5 V"]                # rail / net designators written with a unit (not results)
literal: ["24.4 dBm"]                 # constants used by several cards (part values, requirements)
summary: "..."
context: {in_scope, out_of_scope, conditions: [...], system_figure, system_caption}
decisions: [P3, {findings: [P24, P32]}, P26]      # ids of findings that carry a `decision:`
proposed_changes: [P3, P24]                       # likewise, `proposed_change:`
short_labels: {row_id: "Short label"}
groups: [{name, outside, rows: [...]}]            # the overview map (derived from the cards when omitted)
cards:
  - id: card_id
    short: "Short label"              # the slide title falls back to it
    kind: survey | deep_dive | table   # any other value is an error; ids are unique (an id is a link); a deep_dive has `raised_by:`, not `rows:`
    title: "Full card title"
    literal: ["10 µF"]                # constants used on this card only
    outside: false
    rows: [row ids]                   # survey / table
    raised_by: [row ids]              # deep_dive
    question: "..."
    visual:  {type: asc | formula | kicad | image | table, ...}
    visual2: {...}                    # second stacked visual
    visual_note: "..."
    model: "..."
    inputs: [{text, sheet: manifest-id, page: 18}]
    corners: [...]
    corner_table: {...}
    open_tool: "./run --sim-gui ltspice analysis/<domain>/sim/x.asc"
    commands: ["./run uv run python analysis/<domain>/run.py --show"]
    netlist: sim/x.cir                # or netlists: [...]
    result: {figure: build/x.png | chart: {...}, table: {...}, note: "..."}
    moved: "..."                      # deep dives: how the number moved
    dd_verdict: "..."
    next_step: "..."
    row_next_steps: {row_id: "..."}   # required when a survey/table card spans multiple distinct finding IDs
    changes: "..."
    findings: [P18]                   # merged with the rows' findings; checked against the register
    deep: other_card_id
    no_follow: "why no deep dive"     # forbidden on mandatory-depth findings at Breadth
    row_no_follow: {row_id: "why"}    # per-row wide-band triage (does not blanket the whole card; forbidden on mandatory-depth findings)
conclusions: ["... {row: tx_port_power.worst} dBm ..."]
```

Visual types: `asc` (an LTspice circuit; `y_window`, `moves`, `value_subs`, `scale`, `font`, `keep_labels`, and the optional role
overrides of section 8), `formula` (`title`, `equations`, `notes`), `kicad` / `image` (a file, with optional `board:` / `assumed:`
name lists for the note), `table` (`csv:` or `headers:` + `rows:`, `status_col`, `max_rows`, `note`), `em` (an openEMS structure or its S-parameters, below).

`type: em` draws a field-solver run without knowing the solver and without running it. The domain supplies plain primitives, inline
(`data:`) or from a function (`provider: package.module:function`, called with `args:`); the kit draws them (`tools/cardkit/emfig.py`):

```yaml
visual:                                   # or `result: {em: {...}}` for the result slide
  type: em
  view: structure                         # structure | response
  provider: analysis.layout.sim.em_view:structure
  args: {name: P1}
  mesh: true                              # structure only: overlay the mesh lines the set-up places by rule
```

- `structure`: top view of the modelled copper (the first layer filled, every other layer's plane cut-outs hatched and outlined, one colour per
  layer), signal copper, ground vias, both ports, the reference planes (dashed red), the model window, optional mesh lines, and under it a
  stack-up cross-section along `section: {axis, at}` (copper, antipads, vias, dielectric `er`). The caption line names what is not modelled
  (`not_modelled`). Primitives: `window`, `layers[{name, z, rects}]`, `signal{boxes, discs, barrels}`, `barrels`, `holes`,
  `ports[{label, axis, centre, width, start, stop, layer, ref_layer}]`, `ref_planes[{axis, at, label}]`, `slabs`, `mesh{u, v}`, `section`.
- `response`: |S11| and |S21| in dB against frequency, the answer curve solid and the check curve dashed (`curves[{label, role, s11_db,
  s21_db}]`), `band_hz` shaded, and the row's `limit` (`{s11_db: {value, kind, source}}`) as a red line labelled with its source, or "no limit
  set for this row" when there is none.
- A provider that cannot find its stored result raises, and the card fails validation with the provider's message. The module docstring of
  `emfig.py` is the full primitive list; `tests/test_cardkit_em.py` renders a synthetic structure and sweep.
- The openEMS providers are `analysis/layout/sim/em_view.py` (geometry from the set-up code of `sim/{common,sma_launch,rf_via}.py`, curves from the
  stored runs in `sim/em/`; `analysis/layout/tests/test_em_figures.py` requires both figures on a card for every stored result).

## 4. Templates

Any text field takes:
- `{data: sim/file.json#a.b.c:.2f}`: a JSON or YAML value (a key that contains dots, such as `1.1 MHz`, is handled).
- `{row: row_id.field:fmt}`: `typ`, `worst`, `limit`, `limit_val`, `lo`, `hi`, `margin`, `margin_rel`, `uncertainty`, `status`, `unit`,
  `members`, `corner`. A `:fmt` (`.2f`) applies to the numeric fields. A row with no such number is an error, not a silent "-";
  write `{row: x.typ|n/a}` to print a default. Limits print by one rule (five significant digits, no trailing zeros: "50 ms"
  everywhere), not by the digits of the row that carries them.
- `{fact: name:fmt|default}` from `build/facts.json`; `{data: file#path:fmt|default}` takes the same suffixes. The `|default` is
  printed when the key is missing *or* its value is null (the same for `{fact:}`, `{data:}` and `{row:}`); without one, either is an error.
  The format `d` prints the nearest whole number (`{expr: ...:d}` evaluates in floats, so `3.6` prints `4`).
- `{expr: row(a.worst) - row(b.limit_val):.1f}`: arithmetic over `row()`, `data()` and `fact()` with `+ - * / **`, parentheses, `min`,
  `max`, `abs`, `round` (`round(x)` or `round(x, n)` with a whole `n`; NaN and infinity are errors). Nothing else evaluates (a name, an attribute or another call is an error), and a reference that does not
  resolve is an error. Evaluation is in floats with limits: at most 400 characters and 24 levels of nesting, |exponent| <= 64, |value|
  <= 1e100; `9**9**9` is an error, not a hang.
- A table can be built from data: `table: {data: file#path, columns: [key | {key, label, fmt, default}]}` (a list of records, or a
  mapping whose key is the column `_key`); a missing key without `default` is an error. A CSV table's `columns:` must all exist in the
  file's header (a typo is an error, not a dropped column).

## 5. The typed-number rule and the shadow-result warnings

A result such as "59.2 ms" typed into prose goes stale silently when the model is rerun. `--check` therefore reports every number
followed by a unit (V, mV, A, dB, dBm, ms, MHz, Ω, °C, % ...) that did not come from a template, as a *typed-number warning*
(`typed_number_warnings` in the audit JSON); `--strict-numbers` makes them errors. Exempt:
- a string listed in `literal:` (on the card, or at the top for the whole file): a true constant, a part value or a requirement;
- a string listed in the top-level `names:`: a rail or net designator such as "12 V", which is a label and not a result;
- an `inputs:` entry with a `sheet:` (its figure is tied to the datasheet);
- commands, tool launchers, netlists and file names (not scanned).

A `literal:` or `names:` entry matches only as a whole token: "6 dB" does not hide "23.6 dBm" or "0.6 dB", "24 V" not "1.24 V",
"5 %" not "15 %", "50 ms" not "150 ms", and the "6 dB" of "-6 dB" is another number. Every string of the manifest is scanned
(cards, charts and their labels, inline table cells, `short_labels`, `groups[].name`, `unsettled_label` ...) except the keys listed
in `numbers.NON_PROSE` (ids, files, refs, commands, regexes, drawing parameters). Recognised: units V, Vpp, Vrms, fs, µm, mil, MSPS,
kSPS, LSB, bits, dBi, dBm/Hz, dBc/Hz, nV/√Hz, V/µs, mA/V, °C/W, ppm/°C and the rest of `numbers.UNITS`; scientific notation
(`1.2e3 Hz`); a number in parentheses (`(3.3) V`); LaTeX units in formula visuals (`23.6\,\mathrm{dBm}`, `3.3\text{ V}`). A glued
form ("24V") is a typed number unless it is itself listed in `names:`.

A `literal:` is exempt everywhere in its scope, so it is held to account (warnings, never errors):
- a literal that is a bare number and unit equal (after formatting) to the typical or worst value of a coverage row warns: it is
  probably a result and should be a `{row: ...}` template (a phrase such as "3 dB hybrid" is not a bare value and does not warn);
- a top-level literal used on one card only warns: it belongs in that card's `literal:`; one used nowhere warns: delete it.

Decisions and proposed changes are not retyped. A finding of `spec/findings.yaml` may carry
`decision: {question, recommendation, gate}` and `proposed_change: {area, change, effect, cost, owner, gate}` (or `{see: P4}`); the
manifest lists ids, a `{findings: [..]}` group is one row for one decision that spans findings, and the register text may use the
templates above. The register text goes through the same number rule.

## 6. Charts

`result.figure: build/x.png` shows an image made elsewhere; `result.chart:` is drawn by the kit into the output `fig/` folder
(HTML, PPTX and Markdown use it like a figure) from data, so every number on it is traceable. `type: waveform` (an LTspice `.raw` or
stored samples), `bars` (rows against their limit, or series), `bode` (an AC `.raw` or arrays; crossover, phase and gain margin are
computed) and `xy`; `panels:` places several side by side. The full key list is in `MANUAL.md`.
- The legend sits *below* the axes by default, so it never covers a curve (`legend_at: inside` or a matplotlib `loc` overrides).
- A waveform highlight can say that a corner does not settle: `settled: <ref list>` and `unsettled_label:` replace the label of a
  step whose recorded `settled` flag is false, so an oscillating corner is never labelled as a step deviation.
- `check:` entries fail the chart when what is plotted differs from the recorded measurement (and when the recorded list and the
  plotted steps differ in length). A waveform check compares relative to the recorded value (`tol`, default 0.005); `abs_tol:` adds an
  absolute allowance in the unit of the data (there is no floor on the reference, so millivolt signals are held as tightly as volts).
- Axis labels: `x.label`, `y.label` and (bode) `phase_axis.label` name the axes (the bode defaults "loop gain (dB)" and "phase margin
  form: phase + 180 (deg)" apply only when none is given); `x.scale` also scales the x of `points:` series of an `xy` chart;
  `legend: false` and `legend_at` apply to waveform and xy charts. A waveform `highlight` picks among `use_steps` only.
  A `bars` chart of `rows:` without normalisation marks the `lo` and `hi` of a band limit as ticks.

## 7. What `--check` verifies

`./run uv run python tools/render_cards.py analysis/<domain>/cards.yaml --check [--strict-numbers] [--strict-freshness] [--no-freshness]` writes nothing and exits 1
on any error.

Linkage & anti-drift guards: every `{...}` reference resolves; every `rows:` and `raised_by:` id exists in `coverage.yaml` and no row is on two survey
cards; with `slice_only: false` every row is on a card; every flagged row has a deep dive, a finding, `no_follow:`, or per-row `row_no_follow:`; every `sheet:`
and finding id exists; every `.asc`, `.cir`, CSV and image file exists; every chart builds. In addition, `schema.validate()` enforces three Step 3 anti-drift rules:
- a `survey`/`table` card spanning multiple distinct finding IDs must provide per-row `row_next_steps:` overrides;
- every finding ID listed on a `kind: deep_dive` card must appear in top-level `proposed_changes:`;
- `no_follow:` and `row_no_follow:` are forbidden on mandatory-depth finding IDs (`P2, P18, P36, N1, N2, P4, P22, R4, R5, R7, R15, I9`) on non-`deep_dive` cards (`PLAN.md` §3).

**Stale data** (`tools/cardkit/checks.py`; skipped by `--no-freshness`, which exists for synthetic test fixtures):
- *Freshness record.* `tools/freshness.py` compares the sha256 of the model sources listed in the analysis's `freshness.yaml` with
  `freshness.sha256.json`. A difference, a missing record or a missing input is an error naming the rerun command. An analysis
  without `freshness.yaml` gets a warning (nothing ties its data to its models). Content only: file dates play no part.
- *Stored LTspice runs.* The hash recorded for a `.raw` must be that of the committed `.cir`: a mismatch is an error, a missing
  record a warning. A circuit shown from an `.asc`, or a `.cir` shown as a netlist, is held to the same rule when a stored run of
  that name exists under the analysis's `build/`.
- *Figures.* A `result.figure`, a `visual: image|kicad` file or `context.system_figure` in the analysis's gitignored `build/` is
  fresh when the freshness check passes and the file exists, and must also be no older than the `sim/*.json` it is drawn from
  (error naming the rebuild command). A data file counts only when its content is newer too (modified or untracked in git, or
  committed after the figure), so a cache rewritten with the same bytes does not make every figure stale. A figure outside `build/`
  is not dated and gets a warning. Charts drawn by the kit are redrawn from the data on every render and are not dated.
- *Which data files.* "The data it is drawn from" is the set of files `freshness.yaml` lists under `data:` (any suffix, any folder
  of the analysis); an analysis without that record uses `sim/*.json`. The git dates of those files are looked up once per file
  version and process. The domain's own hand-over (`_shared/handover/*.yaml`) is left out: `run.py` writes it after the pictures,
  so it is an output, not a source of them.
- *Severity.* Every finding shown in an attention list or a card's findings list carries `(severity X)`, read from
  `spec/findings.yaml` by `schema.severity_suffix` / `finding_label`; a card never types it.
- *Not guaranteed.* File dates change on checkout and copy, so the date test is a guard against forgetting to rebuild, not proof;
  the freshness record covers the models' inputs, not a hand edit of a `sim/*.json`; a `.raw` or figure that was never recorded
  is only warned about.

- *Data the cards show.* Every data file a manifest reads (`{data:}`, chart sources, `corners_source`, table `csv:`, `{fact:}` and the
  `data:`/`fact:` references of the coverage rows on its cards) must be listed under `data:` or `inputs:` of the analysis's
  `freshness.yaml`; otherwise a warning "data file X read by card Y is not covered by freshness.yaml" (an error with
  `--strict-freshness`). A derived file in `build/` (`facts.json`, a table CSV) is dated like a figure: older than the `sim/*.json`
  it derives from is an error naming the rebuild command. A table CSV read from `build/` is also a warning: it belongs to the old
  report flow's model, so a card may show numbers that disagree with its verdict; build the table from `sim/` data.
- *Verdict text.* Each row's verdict states its status and the rule `tools/coverage.py` applies: dB units (dBm, dBc, dBFS ...):
  margin in dB, Marginal under 3 dB; other units: margin as a percent of the limit, Marginal under 10 %; a zero limit: the margin in
  the unit, Gap below 0 else Meets (no tight band); a reference: the side of the reference; no limit: Information, or Decision
  needed when the survey entry says so. A margin of two dBm values is in dB. A hand-written `visual_note` that says the assumptions
  are none is an error when the diagram lists assumptions. A card with no `short:` is an error.

**Images.** `result.figure`, `context.system_figure` and `visual: image|kicad` take a PNG or JPEG (the HTML embeds it with its own
MIME type); an SVG is inlined in the HTML (its XML prolog dropped), but the PPTX and the report PDF cannot embed it, so `--check`
reports each one as an error naming the card and the file (convert it to PNG), and a build skips the deck and the report PDF with
the same message. In the report PDF build only the targets of Markdown images are made relative to the repository root
(spaces in a path are fine); prose and code blocks are left as written.

**Tables in the deck.** A table card shows its `visual: table` and, when it has one too, its `result.table` on a second slide; a
survey or deep-dive card shows its `visual: table` and its `result.table` as table slides before its verdict slide (a long table
spreads over several slides, and the slide numbers in layout messages count them). The HTML and the report show the same tables.

**Cut-off text and overflow.** The deck is laid out in a throw-away file (a dry layout pass) with the estimate of
`tools/deck_template.py`; every text that does not fit its box, every title that fits on no line count and every table that runs
past the slide is a `layout:` error. Nothing is cut off to hide a problem: no text ends in "…". A slide title is the card's full
title if it fits on one line, else the `short:`-based title, else it shrinks (to 20 pt), else it wraps to two lines (18 or 16 pt).
A caption or note shows whole sentences that fit, never half a sentence; wide cells wrap. A multi-panel chart (wider than about
1.95:1) is drawn across the whole slide with the verdict on the following slide, which also carries the arithmetic behind each status,
the inputs, corners and commands. The card badge has its own corner; bar labels wrap; a legend below one panel never touches the
next panel's title (the gap between rows widens until it does not).

**Colouring.** Section 8.

## 8. Circuit colouring

An `asc` circuit colours each element by its role, derived from the data:
- **Blue, board part**: the element name is a refdes of the board (read headless from the 2-RX netlist,
  `kicad-cli sch export netlist`, else the sheet files; nothing under `kicad/` is written; `board:` in the manifest names another
  project). A subcircuit's X prefix is ignored (`XU45B` is U45B). The `;board parts:` line of the `.asc` may add names.
- **Orange, assumption**: independent sources (`V*`, `I*`) and any other element that is not on the board.
- **Grey, model element**: behavioural and controlled sources and `.model`-only devices (`B E G F H`, `X` not on the board,
  `D Q M J S W T`).

`assumed_pat`, `board_pat` and `model_pat` (regexes on the element name) are optional per-visual overrides, in that order of
precedence `model_pat`, `assumed_pat`, `board_pat`. The diagram note ("Blue: board parts ... Orange: assumptions ... Grey: model
elements ...") is generated from the actual roles, in the deck, the HTML and the report. `--check` fails if an independent source
is drawn as anything but an assumption (the note would hide it), and warns when a name the `.asc` lists as a board part is not a
refdes of the board.

## 9. Outputs and the exit code

`--check` writes nothing (its charts are drawn in a temporary folder) and ends with `check passed` or `check FAILED`; the line
`validation OK` reports validation only, and a build ends with `build complete` or `build FAILED`. Markdown image links are
relative to the Markdown file. Without `--check`, output goes to `reports/cards/<NN_name>/` (gitignored; never commit it) or `--out DIR`; `--html`, `--pptx`,
`--md` select, `--stem` names the files.

- **The PDFs are required outputs.** The report PDF is built by pandoc with `xelatex` (else `lualatex` when its font loader is
  installed; never `pdflatex`, which cannot set Ω or µ) in **DejaVu Sans / DejaVu Sans Mono**, which has Ω µ ± ≤ ≥ → ° –. There is no
  ASCII substitution. The deck PDF is exported by LibreOffice. A failed build of either prints the tool's error and the command
  exits non-zero (the other outputs are still written); `--no-pdf` skips both.
- *Where the engine runs.* Native: pandoc is not installed natively, so pandoc runs in the `fmcw3-tools` container
  (`./run --docker`) and writes the `.tex`, and the native `xelatex` compiles it (two passes). In the container: pandoc and a
  Unicode engine must both be there; the image used to lack one (pdflatex and an unusable lualatex only), and `docker/Dockerfile`
  now installs `texlive-xetex`; an image built before that gives an error that names the fix (rebuild the image, or `./run --native`).
- A layout problem found while rendering (the same overflow test as `--check`) makes the exit code 1 as well.

## 10. Migrating an analysis

Migrate one analysis at a time, 32 first, then 31, 33, 34, 35: write `cards.yaml` for the full coverage (`slice_only: false`), re-point
its tests, and remove its old deck sources only when the user says so. Leave the models and `coverage.yaml` as they are. The old
standard (`docs/design-review-decks.md`) governs the existing decks until then.
