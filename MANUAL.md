# Workspace manual

How to set up this workspace and use every tool in it. This is the one place to start; each
section links to the detailed doc when there is one. `README.md` says what the board is and how
the repo is laid out.

The rule: a change that adds or changes a tool, a software download or a `./run` mode updates
this file in the same change. `tests/test_manual.py` fails when it falls behind.

## 1. Setup

You need Linux, Docker, git and [uv](https://docs.astral.sh/uv/). You also need native KiCad
10.0.5 for the GUI, the IPC API and native checks. Step by step, including the KiCad PPA pin and
the DigiKey keys: [`docs/setup.md`](docs/setup.md).

```sh
git clone <this repo> && cd fmcw3-ckflight
cp .env.example .env            # then fill in the API keys (never commit .env)
./run checks/run_checks.sh      # builds the fmcw3-tools image on first use
./run uv run pytest tests -q
```

## 2. The `./run` wrapper

Every command goes through `./run`, so it runs the same way on any machine.

| Mode | Runs in | Use it for | Example |
|---|---|---|---|
| `./run <cmd>` | `fmcw3-tools` image if Docker works, else the host | everyday commands | `./run checks/run_checks.sh` |
| `./run --docker <cmd>` | `fmcw3-tools` (KiCad 10.0.5, Python, uv, pandoc, LibreOffice, OpenJDK 25, Freerouting 2.5.0) | forcing the container; the autorouter | `./run --docker kicad-cli version` |
| `./run --native <cmd>` | the host | native KiCad, the KiCad IPC client | `./run --native tools/kicad_ipc.py status` |
| `./run --sim <cmd>` | `fmcw3-sim` (ngspice, LTspice under Wine with spicelib, openEMS, scikit-rf) | simulations and their tests | `./run --sim python3 -m pytest tests/test_sim_smoke.py -q` |
| `./run --sim-gui <cmd>` | `fmcw3-sim`, shown on your X11 desktop | GUI tools in the container | `./run --sim-gui ltspice tests/sim/rc_lowpass_ltspice.net` |

| `./run --sim-batch <cmd>` | `fmcw3-sim`, under a virtual display (no desktop) | batch runs of a Wine tool (LTspice) | `./run --sim-batch python3 -u analysis/31_power/hotplug_ltspice.py ltspice analysis/31_power/build/hotplug_ltspice` |

`--sim-batch` wraps the command in `sh -c 'xvfb-run -a "$@"'` (given as the container's own process, `xvfb-run` hangs).

`--sim-gui` details:
- It grants X11 access only to your own user, revoked when the command exits, and passes
  `--ipc=host` (needed for Wine's shared-memory drawing).
- Text is scaled with `SIM_GUI_DPI` (default 144, which is 150 %), for example
  `SIM_GUI_DPI=192 ./run --sim-gui ltspice`.
- `--print` shows the docker command without running it.
- The Docker modes keep the uv cache and virtualenv in the named volume `fmcw3-tools-uv` (`fmcw3-sim-uv` for the sim
  image), mounted at `/uvenv`, so `./run uv run ...` installs its packages once, not in every container. `./run` prints
  nothing extra. To reset it: `docker volume rm fmcw3-tools-uv`.
- An LTspice netlist (`.net`) opens as text. After a run, right-click the plot and use Add
  Traces. A schematic (`.asc`) opens as a drawing you can probe.

Images: `docker/Dockerfile` (`fmcw3-tools`) and `docker/Dockerfile.sim` (`fmcw3-sim`, first
build about 25 minutes). Both are built automatically on first use. Details:
[`docker/README.md`](docker/README.md).

## 3. KiCad: checks, exports and the open project

- **ERC and DRC gate**: `./run checks/run_checks.sh`. It passes when error counts are not above
  `checks/baseline.json`, with 0 unconnected items and 0 schematic-parity issues. Warning
  counts are only printed: DRC jitters by ±1. `--record` re-records the baseline (use
  `--native`). See [`checks/README.md`](checks/README.md).
- **Two projects**: `kicad/` is the 2-RX design, `kicad-1rx/` the 1-RX variant (root files
  `fmcw3_1rx.*`, revision `1RX-A`), under the same rules. `--project DIR` (default `kicad`)
  selects one for `checks/run_checks.sh`, `parts/bom.py`, `parts/check_jlc.py`,
  `parts/check_digikey.py`, `parts/watch.py` and `tools/kicad_ipc.py status`. For `kicad-1rx` the
  baseline is `checks/baseline-1rx.json` and the parts outputs go to `parts/out/1rx/`; for
  `kicad` paths are unchanged. An unknown directory fails with a message listing the projects.
  Example: `./run checks/run_checks.sh --project kicad-1rx`.
- **Batch work** (ERC, DRC, exports) uses `kicad-cli` through `./run`, with KiCad 10.0.5 in
  the image and on the host.
- **Following along in your open KiCad (IPC API)**: `tools/kicad_ipc.py`, run natively.
  - `status` prints `ipc`, `closed` or `other`.
  - `show --refs ... --nets ...` selects parts and nets on the board so you can see what is
    being discussed.
  - `set-fields` (schematic fields) needs KiCad 11.

  On KiCad 10, live edits are board-only and need the Schematic Editor closed (KiCad freezes
  otherwise). Schematic changes need KiCad closed. Setup, the version pin (`kicad-python`
  0.8.0) and the trial results: [`docs/kicad-ipc.md`](docs/kicad-ipc.md).

## 4. Reports and decks

Each analysis is a folder `analysis/NN_name/` containing:
- `writeup.md` (never `report.md`);
- `deck.yaml`;
- `figures.py`, which regenerates every figure and table into `build/`.

Convention: [`analysis/README.md`](analysis/README.md).

- `tools/whatif.py` is the shared `--set NAME=VALUE` of the models of `analysis/31_power`: one input changed for one run (an ambient,
  `h`, `load.REF=+20%`, a netlist value such as `L5..L7=4.7u`, a limit id or a target key), written to
  `analysis/31_power/build/whatif/` and printed beside the committed result; `--check` never writes. See that runbook's "What if".
- `tools/where.py ANALYSIS NUMBER` (a number as printed, a unit optional: `"24.4 dBm"`; or `--slide N`, `--fact NAME`) traces a printed number, a slide
  or a fact to its data file and key, the model and line that writes it, and the command that reruns the model with `--show`. It reads the exact
  index `build/sources.csv` that `tools/deckkit.py` writes for the kit analyses (33, 34, 35; columns `slide,title,fact,value,file,key,model,line,inputs`)
  and labels those hits `exact`. Only when there is none (31 and 32 write the older `number,key,stored,...` format with `--build`, which is read as
  value-match guesses) or with `--guess` does it match values against `sim/*.json` and the CSV files of `freshness.yaml`, labelled `guess`. Tested by
  `tests/test_where.py`.
- `tools/analysis_index.py [--check]` writes [`analysis/INDEX.md`](analysis/INDEX.md), the list of every analysis folder (number, title,
  status current / superseded by NN / reference / fallback, directive, the question, the report file, the reading order 30 to 35),
  from `analysis/index.yaml`; edit the yaml, never the page. `tests/test_analysis_index.py` fails when a folder under `analysis/`
  has no row or the page is behind the yaml. A new analysis folder gets its row in the same change.
- `tools/deckkit.py ANALYSIS [--check] [--no-pictures]` builds an analysis's `deck.yaml` and `build/sources.csv` from its review data
  file `ANALYSIS/review.yaml` (words and fact references: title, purpose, evaluations, system picture, corners and anchors, checks,
  decisions, risks, backup, reproduce) and the facts in `build/facts.json` and `build/facts_sources.csv`, in the order of
  `docs/design-review-decks.md`. Statuses are derived from the facts and each check's limit and rule (never typed; `rule: reference`
  compares with a reference that is not a limit and gives Above or Below reference floor, or At reference floor when the worst margin is inside the stated `margin.uncertainty`; against a minimum-type reference, whose wrong side is below it, the words are Below, Above or At reference minimum (`deckkit.ref_status`, the same in `tools/coverage.py`); never Gap or Meets), slide references
  are keys (`@@tx@@`, `@@m1@@`, `@@d.key@@`) filled at the build, tables over 12 rows are split, and a number in prose that is not a
  fact (`{name}`), a stated constant (`facts:`) or an allowed phrase (`allow:`, with its reason) is refused. `--check` prints the
  outline and writes nothing. Tested by `tests/test_deckkit.py`. When the folder has a `coverage.yaml` that is not a draft, the
  deck carries the Survey section after the purpose ("Survey: what was looked at", the coverage table, "What the survey flags") and
  `build/coverage*.csv` are written.
- `tools/coverage.py ANALYSIS [--check] [--show [--flagged] [--method M] [--status S]] [--missing] [--build]` checks an analysis's
  survey, `ANALYSIS/coverage.yaml` (survey first, then deep dives: `docs/goals/analysis.md`), against the netlist export of
  `kicad/` (through `analysis/31_power/netlist.py`): the subject is selected from the netlist (sheet, net-name pattern, part class
  or refdes pattern, with exclusions and their reasons), and every item of it must be in exactly one row or one exclusion; a row
  naming what the netlist no longer has is an error. A row's `also: {parts: [..], nets: [..]}` names items it evaluates in a
  second aspect (a junction temperature of a part whose own row is its electrical function): resolved against the subject (an
  unknown or excluded one is an error), shown with the row, not counted for the one-row rule. Each row's numbers are references (`fact:` from `build/facts.json`,
  `data: file#key`; typed only from a datasheet page), a row's `result.corner` is words or `{data: file#key}` (the words its model
  script wrote beside the number, so the corner follows the data), its margin and status are computed, and it is flagged when the worst-case
  margin is under 3 dB or 10 %, it is out of range, not evaluated or has no runnable model, or its uncertainty exceeds its margin
  (a row whose limit has `role: reference` takes no margin rule: it is flagged only when its worst case is on the wrong side of
  the reference, or it is not evaluated, out of range or has no runnable model); a flagged row names its `deep_dive` or `finding`. Evaluations of `review.yaml` with no row behind them are warnings (errors with
  `survey: strict`); `survey: draft` makes missing items warnings and keeps the section out of the deck. No flag: the counts by
  method and status and the problems; `--check` exits 1 on an error and writes nothing; `--show` the aligned table; `--missing`
  the items with no row, by sheet, like parts on one line; `--build` writes `build/coverage.csv`, `coverage_flags.csv`,
  `coverage_counts.csv`, `coverage_excluded.csv` for `{{table:coverage.csv}}` in `writeup.md` and prints the `survey_*` facts
  (an analysis's facts step calls `coverage.for_writeup(HERE)` and merges them). `--help` prints the schema. Tested by
  `tests/test_coverage.py` (a fixture netlist, and every `analysis/*/coverage.yaml` against `kicad/`).
- `tools/analysis_kit.py` (a module, no command line) is what the analysis folders share: `Driver` behind each `run.py`
  (models in order, the loop repeated to its fixed point, `--from`, `--check` that never writes, `--show`, `--set`, `--whatif LABEL`,
  `--case` hook; a whole run writes `freshness.sha256.json`; `analysis/31_power/run.py` and `analysis/33_rf_chain/run.py` are
  built on it), the corner search (`sign_combinations`, `worst_case`, `three_cases` for typical / worst / worst with the local
  temperature, `clamp_temperature` at the rated maximum, `assert_monotonic`), `SimRunner` (LTspice cases cached by the hash of the
  netlist, at most 4 jobs, a printed estimate, `.meas` results and a short `.save` list; run under `./run --sim-batch`;
  `analysis/32_sequencing/simcache.py` is built on it) and `Constants` (datasheet constants with sheet and page, `lookup(name)`;
  `analysis/31_power/datasheet.py` is built on it). Tested by `tests/test_analysis_kit.py`.
- `tools/new_analysis.py NN name [--out DIR] [--dry-run]` starts an analysis from the kit: it writes `analysis/NN_name/` (`run.py`
  on `analysis_kit.Driver`, `review.yaml` with every section of `tools/deckkit.py` and a comment per field, `coverage.yaml` (the
  survey, a draft), `writeup.md` (the Survey section first), `README.md` from `analysis/RUNBOOK_TEMPLATE.md` (the survey-first
  outline and its "What if" section), `freshness.yaml`) and `tests/test_name.py` (stubs for the netlist
  dependency and the second method, skipped until filled). It never overwrites and refuses a number already used. Tested by
  `tests/test_new_analysis.py`.
- `build_report.py` reads an analysis's `freshness.yaml` (data, inputs, check): stale data (an input whose sha256 differs from the record
  `freshness.sha256.json` written with the data, or no record, or a failing check; file dates are not compared, so a checkout or
  `touch` is no false alarm; the shared helper is `tools/freshness.py write|check ANALYSIS`, and an analysis's full run writes the
  record) stops the build; `--allow-stale` stamps STALE on the title slide and the report, `--no-model-check` skips the check, `--no-template`
  draws the deck on the default layout when the template (untracked, `reports/templates/`) is missing.
- `./run tools/build_report.py analysis/NN_name [--targets NAME] [--check]` builds three files:
  `reports/NN_name.pdf`, `reports/NN_name.pptx` and `reports/NN_name_ppt.pdf` (the slides as a
  PDF).
- `./run tools/build_report.py analysis/NN_name --deck-only` builds only `reports/NN_name.pptx` (no pandoc report, no
  LibreOffice): use it while iterating on slides and build the three files once at the end. `--no-pdf` skips only the
  LibreOffice export (`NN_name_ppt.pdf`). `--check` is unchanged.
- `--check` writes no tracked file: `figures.py` rewrites the kit analyses' `deck.yaml`, and `--check` restores the committed copy
  and fails with "deck.yaml is behind review.yaml" when they differ (regenerate it with `tools/deckkit.py` and commit). A build
  also writes `reports/NN_name.build.json` beside the built files (commit, dirty flag, freshness, UTC date; gitignored).
- `./run tools/build_all.py [--check]` rebuilds every analysis; with `--check` it also lists any built report older than the
  last commit of its analysis (from the `.build.json` stamp; a note, not a failure).
- `archive: true` as a top-level key in `deck.yaml` (next to `slides:`) makes both tools write that
  analysis to `reports/archive/` instead of `reports/`. The sources stay in place. Archived:
  `00_baseline`, `01_parts`, `02_pa`, `03_sourcing`, `11_board_1rx`, `12_rail_loads`,
  `15_rx1_powerup`, `20_adc_2rx_apply`.
- `fallback: true` as a top-level key in `deck.yaml` makes `tools/build_all.py` leave that analysis
  out (`build_report.py` still builds it on request). Used by `20_adc_2rx_apply` (par-20): the
  AD9238 record, which describes commit `f9f6565` and not the current `kicad/`; and by
  `15_rx1_powerup` (ana-02, superseded by `32_sequencing`) and `12_rail_loads`.
  [`reports/README.md`](reports/README.md) lists the current reports first, then the archive.
- `template: <path>` as a top-level key in `deck.yaml` (a pptx such as
  `reports/templates/CPSL@Duke_Template.pptx`) draws the deck on that file's title slide and its
  "Body slide Type 1" layout (`tools/deck_template.py`), drops the template's sample slides and the
  theme's shape shadows, and adds the layouts `outline`, `summary`, `figure`, `figure_pair`,
  `figure_bullets`, `table` (split across slides when long, cell colours by rule) and `followup`.
  The keys of each are in [`analysis/README.md`](analysis/README.md). `--check` draws the deck in
  memory and fails on a title that wraps to a second line, a missing figure or table, an unknown
  chip or colour, and text the estimate says does not fit its box. A deck without the key builds as
  before. The deck PDF needs the Arial metric fonts (Liberation Sans): with `./run` in a container
  that lacks them LibreOffice substitutes a wider font and the titles wrap, so export a template
  deck's `.pptx` with the host LibreOffice when the container shows wrapped titles.
- Figures drawn from the boards and sheets (`analysis/13_parts_final/figures.py`: board maps,
  part previews, schematic crops) read `kicad/` and `kicad-1rx/` headless and work through `./run`
  in either mode: board geometry comes from `board_geom.py` under the system Python that has
  `pcbnew` (the KiCad 10 install on the host, `/usr/bin/python3` in the image), and the schematic
  pages from `kicad-cli sch export pdf` rendered and searched with Ghostscript (`gs`, in both).
  What each figure shows, and the record each number is read from, is in
  `analysis/13_parts_final/figures.yaml`.
- The slides of "Changes to the existing 2-RX board" (`analysis/13_parts_final/deck.yaml`, a
  design-review reference deck) are written by `deck_gen.py`, which `figures.py` calls on every build, from
  `decisions.yaml` (its `review` entries), the target set (`--targets`), `parts/out/routes.csv` and the
  net diff: purpose and decisions needed, the bottom line, one slide per change tagged "Change N"
  (decisions and risks first, with a board image), the decisions of 2026-12-03, risks and actions, and a
  Backup. The list of changes is the diff of upstream's schematic (commit 5fba6a3) against `kicad/`
  made by `./run analysis/13_parts_final/net_changes.py [--check]` (it writes
  `analysis/13_parts_final/build/net_changes.csv`); the build stops when a change has no entry under
  `review` or an entry has no change. The report text keeps the 2-RX items of the register; the shelved
  1-RX items are in its appendix A2 only. Edit
  `decisions.yaml` (or `figures.yaml`), never `deck.yaml`;
  `python3 analysis/13_parts_final/deck_gen.py` rewrites it alone. `tests/test_par13_deck.py` and
  `tests/test_net_changes.py` check the structure. The template file `reports/templates/CPSL@Duke_Template.pptx` is not
  committed (built `.pptx` files never are): keep a copy at that path to build or check the deck.
- The 2-RX AD9238 apply report (par-16, `analysis/20_adc_2rx_apply/`) is the fallback record since par-20: the
  board carries the LTC2292 again, the report is archived and not in `build_all.py`, and its runbook says to build
  it from a worktree at `f9f6565`. It has a runbook,
  [`analysis/20_adc_2rx_apply/README.md`](analysis/20_adc_2rx_apply/README.md): the rebuild command
  (`./run tools/build_report.py analysis/20_adc_2rx_apply`), each step with its command (thermal,
  supply rejection, power-up board facts and simulation, the schematic apply script), the inputs, the
  outputs, the tests of the headline numbers (`tests/test_par16_report.py`) and the known gaps.
  `figures.py` there reads `kicad/` headless (sheet images, netlist, ERC, DRC, the BOM check) and writes
  `deck.yaml`; it never writes under `kicad/`.
- A deck whose slide order is fixed (the parts-availability deck) sets `targets: false` at the top
  of `deck.yaml`, so `build_report.py` adds no design- or performance-targets slides to it.
- Built files are gitignored and never committed (`reports/archive/` too): rebuild them locally.
- Target sets live in `analysis/targets/*.yaml` and load through `tools/targets.py`:
  - a `design` group (required, printed first): band, chirp bandwidth, IF band (`if_min_hz`,
    `if_max_hz`, `if_max_stretch_hz`), output sample rate, TX power, ambient, 12 V input, board
    growth, platform speed, board quantity; each value is `set` (with the date the user set it),
    `derived` or `open`;
  - an optional `performance` group: the user's link-budget items and the chirp, `open` with the
    old value as a placeholder.

  Range resolution is derived from the bandwidth. The requirements behind the default set are
  numbered in [`docs/requirements.md`](docs/requirements.md).
- **Derived limits**: `tools/limits.py` loads `analysis/targets/limits.yaml` and recomputes every
  limit an analysis tests against from the target set (`--targets NAME` for another set, `--table`
  prints them). Each limit is `derived`, `set` (an allowance the user confirmed, with its date) or
  `open` (no value; it says what settles it); the file fails to load when a stored value is stale.
  `tests/test_limits.py` works each by hand. What the board gives the user's own link budget is
  [`docs/board-parameters.md`](docs/board-parameters.md).
- **Capability charts**: `analysis/30_requirements/capability.py [--targets NAME]` draws beat
  frequency, range window, IF response, resolution, velocity, range, noise floor, the band and the
  IF-limit trade from the existing rf-01 models into `analysis/30_requirements/capability/`
  (committed for the default set; `build/NAME/` for another).
- **Requirements deck** (`analysis/30_requirements`): styled like the final parts deck. `plain.yaml` holds the plain titles,
  one-line reasons, board-today text and finding lines (numbers are `{tokens}` filled from the records); `deck_figs.py` draws the
  charts and the board images (it imports the board drawing of `analysis/13_parts_final`); `figures.py` writes `deck.yaml` and the
  report text. The deck layouts `outline` (per-slide `col_x`/`col_w`, text cells), `summary` (`pills`, `val_w`, `size`, `gap`: the space between rows, 0.24 in, 0.12 for an item slide of nine rows) and the new
  `figure_table` (figure over a table with highlighted rows) are in `tools/deck_template.py`; `tests/test_requirements_deck.py`
  checks the plain text and the slide list.
- **Deck pictures** (`tools/pictures.py`, ana-10): the pictures the "Methods" slides of every analysis deck use.
  `sch_crop(root_sch, refs, out, cache_dir)` crops the sheet that holds the refs from the headless PDF export
  (`kicad-cli sch export pdf`, Ghostscript) with each part boxed; `board_picture(pcb, refs, out, cache_dir, zoom=)` draws the
  board with the footprints red (pcbnew, read only); `circuit_diagram(path, out, labels)` draws a ladder circuit from a
  committed `.cir` or `.asc`, each part labelled with its value and the KiCad refdes in `labels` (`group_parallel=True`, or
  `--group` on the command line, draws parallel parts of one value as one symbol naming them all). The deck layouts `steps`,
  `figure` and `table` take a `tag` ("Method 2": a navy chip under the title) as `summary` does. They reuse
  `sch_geom.py` and `board_geom.py` of `analysis/13_parts_final`. By hand:
  `./run uv run python tools/pictures.py sch kicad/fmcw3.kicad_sch out.png C64 FB11`,
  `./run --native uv run python tools/pictures.py board kicad/fmcw3.kicad_pcb out.png U17 U18 --zoom 12`,
  `./run uv run python tools/pictures.py circuit analysis/31_power/sim/hotplug_jack.cir out.png V1="adapter (CON2)"`
  (output paths inside the repository for the Docker mode). `tests/test_pictures.py` checks that every netlist element is drawn.
- **LTspice schematics a person can read** (`tools/asc_draw.py`, analysis audit 2026-12-12): the shared drawer of the committed
  `.asc` files. A generator describes rows (`Drawing(elements, title=, source=, refs=, directives=, labels=)`, then per row
  `start(net)`, `series(name)`, `shunt(*names, up=)`, `block(name, inp=, out=, feedback=)`) and `D.asc()` writes the schematic with
  wires, left to right, shunt parts to a ground symbol, net labels only on ground, supplies, nets drawn in two places and the
  probe nets in `labels`, engineering values (`50.2991u`), lumped parts named for their members (`C77..C84, 8 x 100n`) and a text
  block (title, sheets, board refdes, visible directives). It refuses a drawing with a missing or overlapping part, a crossing
  wire, or a circuit other than the netlist (`read_asc` + `same_circuit`, the check the tests share). Analysis 34 uses it
  (`if_model.asc_text`); the module text lists the steps for 31, 32, 33 and 35. By hand:
  `./run --native python3 tools/asc_draw.py --check analysis/34_if_adc/sim/if_chain.asc analysis/34_if_adc/sim/if_chain.net`
  (Python read-back), `./run --sim-batch python3 tools/asc_draw.py --readback ASC NET [--ignore-directive REGEX]` (LTspice's own
  netlist of the `.asc`, `-netlist` through spicelib), `./run python3 tools/asc_draw.py --png ASC [-o OUT]` (a matplotlib picture
  of the schematic, default `analysis/NN/build/<stem>.png`; LTspice cannot export one headless) and `--stats ASC` (symbol, wire and
  flag counts, layout problems). `tests/test_asc_draw.py`.
- **Evidence cards (cardkit)** (`tools/render_cards.py`, `tools/cardkit/`): one declarative `cards.yaml` per analysis, beside
  its `coverage.yaml` and sim JSON, renders an HTML audit page, a PowerPoint deck (+PDF), a Markdown report (+PDF) and an audit
  JSON. It sits beside the older `build_report.py` flow and does not replace it yet. Examples (and the test fixtures) are in
  `tools/cardkit/examples/{31_power,32_sequencing,33_rf_chain}/cards.yaml`.
  `./run uv run python tools/render_cards.py tools/cardkit/examples/32_sequencing/cards.yaml --check` validates (every reference
  resolves, every coverage row is on a card, flagged rows have a deep dive or finding, sheets and findings exist) and writes
  nothing; without `--check` it writes to `reports/cards/<NN_name>/` (gitignored; `--out DIR`, `--html`, `--pptx`, `--md`
  select). The specification is [`docs/cardkit.md`](docs/cardkit.md); this section is the command reference.
  *Both PDFs are required outputs*: the report PDF (pandoc + xelatex, else lualatex, set in DejaVu Sans, which has Ω µ ± ≤ ≥ → °)
  and the deck PDF (LibreOffice). A failed PDF build prints the error and the command exits non-zero (the other outputs are still
  written); `--no-pdf` skips both. Natively pandoc runs in the container and writes the `.tex` and the native xelatex compiles it;
  inside the container the image needs `texlive-xetex` (added to `docker/Dockerfile`: rebuild with `docker build -t fmcw3-tools
  docker/`, or use `./run --native`).
  *`--check` also finds stale data and cut-off text.* It runs `tools/freshness.py` for the analysis (an analysis without
  `freshness.yaml` gets a warning; a changed model input or a missing record is an error), checks every stored LTspice `.raw` (and
  the `.asc` or `.cir` shown for it) against the hash of its `.cir`, and fails a figure in the analysis's `build/` that is older than
  the `sim/*.json` it is drawn from (the message names the rebuild command; a figure outside `build/` is only warned about; file
  dates are unreliable after a checkout, so this is a guard, not proof). The figure test compares with the data files that `freshness.yaml` lists under `data:` (any suffix or folder; without a record,
  `sim/*.json`). `--no-freshness` skips these (synthetic fixtures). It lays
  the deck out once in a throw-away file: text that does not fit its box, a title that fits on no line count or a table past the
  slide is a `layout:` error; nothing is cut off with "…" (a title uses the full card title, else the `short:` one, else shrinks or
  wraps), and a multi-panel chart gets the full slide width with the verdict on the next slide. Chart legends sit below the axes. `legend: false` hides the legend of a waveform or xy chart and `legend_at: inside` (or a matplotlib `loc`) moves it; a
  `bode` chart takes its axis labels from `y: {label, unit}` and `phase_axis: {label}`.
  *Circuit colours come from the data*: a name that is a refdes of the board (read from the 2-RX netlist, nothing under `kicad/` is
  written) is a blue board part; independent sources and every other element not on the board are orange assumptions;
  behavioural, controlled and `.model`-only elements are red model elements. The diagram note is generated from those roles
  (`--check` fails if an independent source is not an assumption, and warns about a board part that is not on the board);
  `assumed_pat`, `board_pat` and `model_pat` stay as overrides.
  *Numbers in text come from data, never from the author's hand.* Any text field takes `{row: id.field}`, `{data: file#key:.2f}`,
  `{fact: name}` and the expression form `{expr: row(a.worst) - row(b.limit_val):.1f}`: arithmetic (`+ - * / **`, parentheses,
  `min`, `max`, `abs`, `round`) over `row(id.field)` (typ, worst, limit_val, lo, hi, margin, margin_rel, uncertainty),
  `data(file#key)` and `fact(name)`, then an optional format; nothing else is evaluated (a name, attribute or other call is an
  error, as is any reference that does not resolve). `--check` also reports every number followed by a unit (V, mV, A, dB, dBm,
  ms, MHz, Ω, °C, %, µF ...) that is typed rather than produced by a template, as a *typed-number warning* (also in the audit
  JSON as `typed_number_warnings`); `--strict-numbers` makes them errors. Declare a true constant (a part value, a requirement,
  a requirement) in `literal: ["470 nF", ...]` on the card or at the top of the manifest, and a rail or net designator such as
  "12 V" in the top-level `names: [...]`; `--check` warns about a literal that equals the typical or worst value of a coverage
  row (it should be a `{row: ...}` template), a top-level literal used on one card only (move it to the card) or on none; an `inputs:` entry with a
  `sheet:` is exempt (its figure is tied to the datasheet); commands, tool launchers, netlists and file names are not scanned.
  *Decisions and proposed changes live in the findings register.* A finding in `analysis/30_requirements/findings_register.yaml`
  may carry `decision: {question, recommendation, gate}` and `proposed_change: {area, change, effect, cost, owner, gate}` (or
  `{see: P4}` to point at the entry that holds the text); `docs/findings.md` does not show them. The manifest lists ids:
  `decisions: [P3, {findings: [P24, P32]}, P26]` (a `{findings: [...]}` group is one row for one decision that spans findings) and
  `proposed_changes: [...]` likewise; the register text may use the templates above and is resolved against the listing analysis.
  An inline dict entry is still accepted and is subject to the typed-number rule. `tests/test_cardkit.py`.
  *Fixes of the independent check (F1-F8)*: `literal:`/`names:` match whole tokens only ("6 dB" no longer hides "23.6 dBm"); every
  manifest string is scanned except ids, files, refs and commands, with LaTeX units, `(3.3) V`, `1.2e3 Hz` and more units (Vpp, µm,
  MSPS, LSB, dBm/Hz, nV/√Hz, V/µs, °C/W, ppm/°C ...); a glued "24V" needs `names:`; `{expr:}` is capped (no `9**9**9`);
  `{row: id.field:.2f}` formats and `{row: id.typ|n/a}` defaults, a missing number is an error; a card needs `short:`;
  `table: {data: file#path, columns: [...]}` builds a table from JSON; `--check` warns when a data file a card reads is not covered
  by the analysis's `freshness.yaml` (`--strict-freshness`: error), dates `build/facts.json` and build tables against `sim/`, and
  warns about a table read from `build/`; verdict text names the rule `coverage.py` applies (dB margins for dBm, zero-limit and
  Decision needed rows); `--check` writes nothing and the CLI ends with `check passed` / `build complete` / `... FAILED`; Markdown
  image links are relative. *Fixes of the second audit (M1-M3)*: the survey filter and search work together, the sidebar search finds refdes, a copy
  button works on `file://`; an SVG figure is inlined in the HTML but is a named `--check` error for the PPTX and the report PDF
  (convert it to PNG); the deck shows `result.table` and a survey card's `visual: table`; slide numbers in layout messages follow
  long tables; `.cir` `.param` values take SPICE suffixes and signs; `tests/test_cardkit_agy2.py`. `tests/test_cardkit_fixes.py` runs on the synthetic analysis `tests/fixtures/cardkit/fx` (it needs no
  gitignored data or template).
  *Built-in result charts.* A card's `result:` takes `figure: build/x.png` (an image made elsewhere) or `chart:` (drawn by the
  kit into the output `fig/` folder and used by HTML, PPTX and Markdown like a figure; `--check` draws it, so a missing file or
  key is a validation error). All numbers on a chart come from data; the manifest holds labels only (titles and labels go through
  the template resolver and the typed-number rule; a label may use `{v:.1f}`-style placeholders for the plotted value). One chart is
  `type: waveform | bars | bode | xy`; `panels: [ {type: ...}, ... ]` with `cols:`, `widths:`, `size: [w, h]`, `wspace:` and a
  top `title:` puts several side by side. Common: `title`, `x:`/`y:` axis `{label, unit, scale, range, log}` (the unit is added to
  the label; `scale` multiplies data into the shown unit), `limit:`/`limits:` (`{row: id, label}` takes the row's limit, a band
  gives two lines, `optional: true` skips a row without one; `{value: <ref>, label, source, scale, style: dashed|dotted, axis}`;
  a label may use `{v}`, `{text}`, `{unit}`, `{src}`; each line is labelled with value and source). A data reference `<ref>` is
  `"file.json#a.b.c"`, `{data: file#a.*.c}` (`*` walks a list or dict), `{data, where: {k: v}, field, match: {k: <ref list>}}`
  (a column of a list of records), `{row: id.field}`, `{fact: n}`, `{expr: "..."}`, `{csv: file, col: c}`, `{cir: file.cir,
  param: p}` (a `table(case, ...)` list or a scalar `.param`), with optional `index`, `scale`, `offset`.
  `waveform`: `raw:` (an LTspice `.raw`, `.step` runs split), `trace: "V(out)"` (an expression over `V()`, `I()`, `+ - * /`),
  or `samples: {x: <ref>, y: <ref>}` (lists per step) when there is no raw; `x: {window: [t0, t1], zero: window|<number>|<ref>,
  range}`, `y: {focus: typical}`, `detrend: mean`, `baseline: <ref list per step>`, `use_steps: [i, ...]`, `colour: by_step`
  with `step_labels: [..]` or `{cir, template: "case {n}: L {lc*1e6:.1f} uH"}`; `highlight: {typical: <step>, worst: <step>}`
  where a step is an index, `{rule: max_peak|min_dip|max_final|min_final|max_pp}`, `{from: <ref list>, pick: argmax|argmin}` or
  `{cir, match: {param: "expr"}}`, plus `label`, `value: <ref list per step>` (the recorded measurement shown in the label) and
  `others_label`; `mark: peak|dip`; `check: {value: <ref list>, tol, abs_tol}` fails the chart when the plotted peaks differ from the
  recorded measurement (relative `tol`, default 0.005, plus an absolute `abs_tol` in the trace's unit). `bode`: `raw:` + `response: "-V(out)/V(fbx)"` (an AC `.raw`) or `curves: {freq, gain_db, phase_deg}`;
  crossover, phase margin (180 + phase at 0 dB) and gain margin (at -180 degrees) are computed and marked; `highlight` as above
  (`rule: min_pm`; labels may use `{pm}`, `{fc}`, `{gm}`, `{f180}`, `{step}`), `pm_limit:`, `gm_limit:`, `phase: margin|raw`,
  `stack:`, `check: {pm_deg: <ref list>, fc_hz: <ref list>, tol_deg}`. `bars`: `rows: [ids]` (typical and worst of coverage rows,
  coloured by row status, `labels:`, `extra: [{label, values: "file#rows.{id}.key", kind: marker}]`), or `items: [{label, typ, worst,
  limit, role}]`, or `categories: [..] | {cir, template}` with `series: [{label, role: typical|worst|other|neutral, kind: bar|marker,
  marker, values: <ref> | [<ref>, ..], fmt, label_pos}]`; `normalise: margin|percent` plots value minus limit (positive is inside)
  or that as % of the limit so rows with different limits and units share a chart (the limit is the zero line); without it equal
  limits give one line and different limits one tick per row (rows of different units are an error); `orient: v|h`,
  `style: dumbbell`, `fmt`, `value_axis`. `xy`: `series: [{x, y, label, role, style: line|marker|both|step}]` with columns of `source:`
  (CSV or JSON) or refs, or `{points: {data: <dict>, key: "regex with groups", x: 1, group: 2}, label: "f {g}"}` for keys that carry
  coordinates; `marks: [{role: typical|worst, x: <ref>, y: <ref>|limit, label: "{x:.2f}", offset}]`. A waveform `highlight` entry takes
  `settled: <ref list>` and `unsettled_label:` to relabel a corner whose run did not settle (so it is not shown as a step deviation). A raw file is checked
  against `build/<run>/ltspice.json` (the hash of its `.cir`; a mismatch is a validation error), and a missing raw (build/ is
  gitignored) is an error that names the card's rerun command unless `samples:`/`curves:` are given. What each chart marked is
  in the audit JSON (`cards[].chart`).
- `analysis/31_power/crops.py`: draws the KiCad schematic crops and the power-tree picture the 31_power evidence cards show (`build/crops/*.png`, read-only on `kicad/`; `--only NAME` for one). `./run --native python3 analysis/31_power/crops.py`; `survey.py --tables` writes the tracked `sim/survey_tables.json` (limits, worst cases, anchors) the cards read; `tests/test_cards_31.py` checks the cards.
- `analysis/32_sequencing/crops.py`: draws the KiCad schematic crops the 32_sequencing evidence cards show (`build/crops/*.png`, read-only on `kicad/`; `--only NAME` for one). `./run --native python3 analysis/32_sequencing/crops.py`; `tests/test_cards_32.py` checks the cards.
- **Findings register**: edit `analysis/30_requirements/findings_register.yaml`, then
  `./run uv run python analysis/30_requirements/render_findings.py` rewrites
  [`docs/findings.md`](docs/findings.md) (`--check` fails when it is stale).

## 4a. Analyses: how to reproduce

Every analysis folder has a runbook `README.md` (template: [`analysis/RUNBOOK_TEMPLATE.md`](analysis/RUNBOOK_TEMPLATE.md),
checked by `tests/test_runbooks.py`): the one rebuild command, each simulation or model step with
its command and the command that opens it in a GUI where one exists, the inputs with sources, the
outputs, the tests of each headline number, and the known gaps. Each deck ends with a "How to
reproduce" slide that points at it. A rebuild reads the stored results; a simulation is rerun only
through its own step. Where the runbook says there is no `.asc`, the LTspice netlist is generated
at run time and has no GUI form yet (a known gap).

| Folder | What it answers | Rebuild command | Simulation tools | Runbook |
|---|---|---|---|---|
| `analysis/00_baseline` | how many ERC and DRC items the inherited board carries, and which goal handles each | `./run tools/build_report.py analysis/00_baseline` | none (`kicad-cli` ERC and DRC against `checks/baseline.json`) | [`README.md`](analysis/00_baseline/README.md) |
| `analysis/01_parts` | does every BOM line have an orderable part; JLC, consign or hand-solder; cost | `./run tools/build_report.py analysis/01_parts` | none (BOM and availability tools, stored `parts/out/`) | [`README.md`](analysis/01_parts/README.md) |
| `analysis/02_pa` | which replacement for the discontinued TQP5525 (U14) meets the board's requirements | `./run tools/build_report.py analysis/02_pa` | none (datasheet table and level arithmetic) | [`README.md`](analysis/02_pa/README.md) |
| `analysis/03_sourcing` | how each line JLC could not assemble gets onto the board, JLC first, and its cost | `./run tools/build_report.py analysis/03_sourcing` | none (cost model in `figures.py`) | [`README.md`](analysis/03_sourcing/README.md) |
| `analysis/11_board_1rx` | what turns the 2-RX board into the 1-RX board (U8 AD9237, RX chain 2 not fitted), and the data path | `./run tools/build_report.py analysis/11_board_1rx` | LTspice through spicelib (`./run --sim`), Python hand models, pcbnew, grid router | [`README.md`](analysis/11_board_1rx/README.md) |
| `analysis/12_rail_loads` | RETIRED, superseded by `analysis/31_power` (fallback record; not in `build_all.py`; tests removed): does the buck inductor hold the real rail currents (1V0, 3V8, 5V6), both boards | `./run tools/build_report.py analysis/12_rail_loads` | Python models, `kicad-cli` netlists (no circuit simulation) | [`README.md`](analysis/12_rail_loads/README.md) |
| `analysis/13_parts_final` | the record of every parts decision on both boards, with options, sourcing and follow-ups | `./run tools/build_report.py analysis/13_parts_final` | none (records check; pcbnew and `kicad-cli` figures) | [`README.md`](analysis/13_parts_final/README.md) |
| `analysis/14_parts_availability` | is every fitted part in stock for `board_quantity` boards, by route | `./run tools/build_report.py analysis/14_parts_availability` | none (stock snapshot rule of `parts/availability_report.py`) | [`README.md`](analysis/14_parts_availability/README.md) |
| `analysis/15_rx1_powerup` | RETIRED, superseded by `analysis/32_sequencing` (1-RX record; archived and not in `build_all.py`; its tests stay with the 1-RX scripts): on the 1-RX board, do the ADC pins stay inside their clamp limits through power-up and does the FPGA come up in order | `./run tools/build_report.py analysis/15_rx1_powerup` | LTspice through spicelib (`./run --sim`), pcbnew grid search, `kicad-cli` netlist walk | [`README.md`](analysis/15_rx1_powerup/README.md) |
| `analysis/16_adc_2rx` | can the 2-RX U8 become the JLC-stocked AD9238: power, routing, input drive | `./run tools/build_report.py analysis/16_adc_2rx` | Freerouting 2.5.0 (`fmcw3-tools`), LTspice through spicelib, pcbnew, Python power model | [`README.md`](analysis/16_adc_2rx/README.md) |
| `analysis/33_rf_chain` | the RF level plan of the 2-RX (ana-03; the former `17_rf_chain` was moved here, the 1-RX is shelved and not reported): the whole analysis in one command, `./run --native python3 analysis/33_rf_chain/run.py [--check] [--show] [--from NAME] [--set NAME=VALUE] [--whatif LABEL]` (every model in order, the stage-table loop iterated to its fixed point; a whole run writes `freshness.sha256.json`, the hash of the inputs named in `freshness.yaml`, and `tools/build_report.py` stops on stale data (`--allow-stale` stamps it); `--set` is the what-if of `tools/whatif.py`, each model that owns the input runs alone in `build/whatif/<tag>/` and prints what changes beside the committed result; `tools/where.py` finds a number's source in `build/sources.csv`); power at every node of the TX, LO and RX paths at 5.8 GHz, cascade noise figure, margin to each part's limit, findings ranked by risk and the decisions they leave. The stage table `stages.csv` (`./run uv run python analysis/33_rf_chain/build_stages.py`) gives typical, minimum and maximum per stage, the requirements' ambient, each part's rated range and ana-01 local temperature, and the vendor-file gain where one is on record; the 2-RX values are read from the netlist when it is built; the splitter bound for the unterminated ADF4158 input (finding R5) is `./run uv run python analysis/33_rf_chain/splitter.py [--show] [--check] [--set NAME=VALUE]` (prints its table, writes `splitter.json`, `--set` changes one input for one run); the coupler Z1 and the `/LO` route loss (finding R6): `coupler_geometry.py` (board file to JSON), the openEMS run `./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py [--case NAME] [--force]` (4 jobs at most, cached per case in `runs/ana-03/coupler_cache/`) and `./run --native uv run python analysis/33_rf_chain/coupler.py [--show [CASE]] [--check] [--set NAME=VALUE]` (case, loss_per_mm, via_loss) (writes `coupler.json`); the receive path to the mixer output with both sidebands of the front-end noise, the gain blocks on 3.0 V and the mixer outputs through 49.9 ohm (finding R8): `./run --native uv run python analysis/33_rf_chain/rx_path.py [--show] [--check] [--verbose] [--set NAME=VALUE]` (R51..R54, R49, ambient, vset, leg_ma, r_out, f_beat_khz) (writes `rx_path.json`, `rx_path.csv`; the datasheet readings are in `rxdata.py`); overload and protection (finding R4, R14, R15): `./run --native uv run python analysis/33_rf_chain/overload.py [--show] [--check] [--verbose] [--set NAME=VALUE]` (refdes, tx_rx_isolation_db, margin_db, vset, ambient, ambient_cold, leak_delay_ns, pa_off_gain_db, esd_kv, shunt_l_nh, esd_c_pf) (TX leakage against each stage's 1 dB point and absolute maximum, the isolation for the margin, the LNA bring-up rule, ESD and DC-return options, the LO with the PA off; writes `overload.json`, `overload.csv`; the constants are in `overdata.py`); the TX output (findings R9, R1, R16, R17): `./run --native uv run python analysis/33_rf_chain/tx.py [--show] [--check] [--verbose] [--set NAME=VALUE]` (refdes, tx_power_min_dbm, ambient, ambient_cold, harmonic_limit_dbc, filter_loss_db, pa_edge_gain_db) (TX power at the SMA in six cases with the temperature curves of the PA and VCO against the requirement, the VCO-sourced harmonic ceiling with the unpublished parts marked, what a filter after Z1 needs, the PA's pin 9 against both Qorvo evaluation schematics; writes `tx.json`, `tx.csv`; the readings are in `txdata.py`); the survey models of the audit (the model of record for the levels): the full-chain S-parameter cascade `./run --native python3 analysis/33_rf_chain/survey_cascade.py [--show] [--check] [--set ROW=VALUE] [--worst NAME]` (a row of `data/corners.yaml`, `ROW.lo=` / `ROW.hi=` its ends; `--worst` recomputes one headline worst case from its recorded frequency and phases; writes `sim/survey_cascade.json`, a few seconds) and Z1 by a second method `./run --native python3 analysis/33_rf_chain/coupler_lines.py [--show] [--check] [--set NAME=VALUE]` (z1_copper_mm, z1_mesh_db, gap_mm, w_mm, h_mm, er; writes `sim/coupler_lines.json`, about 25 s) | `./run tools/build_report.py analysis/33_rf_chain [--targets NAME]` | Python level model (`level_plan.py`, any target set), LTspice through spicelib for the passive benches (`./run --sim-gui ltspice analysis/33_rf_chain/sim/passives.asc`), `kicad-cli` netlist and sheets | [`README.md`](analysis/33_rf_chain/README.md) |
| `analysis/34_if_adc` | the receive path of the 2-RX from the mixer output to the decimated samples (ana-04; the IF and ADC input models of `16_adc_2rx` and `11_board_1rx` were moved here): the whole analysis in one command, `./run --native python3 analysis/34_if_adc/run.py [--check] [--show] [--from NAME] [--set NAME=VALUE] [--whatif LABEL]` (eight models in order, no loop, under a minute; a whole run writes `freshness.sha256.json`, the hash of the inputs named in `freshness.yaml`, and `tools/build_report.py` stops on stale data; `--set` is the what-if of `tools/whatif.py`: a part of the netlist by refdes for the analytic IF gain and the headroom, `isolation_db`, `rcs_m2`, `ramp_s`, `antenna_gain_dbi` for the headroom, every target of the set (`sample_rate_hz`, `chirp_duration_s`, `tx_power_dbm`, ...) plus `rcs_m2`, `snr_detect_db`, `extra_loss_db` for `range_model.py`, and every target for `noise.py` and `decimator.py`, nothing written, the committed result printed beside the new one); the IF gain and its corners (`if_model.py [--show] [--set REF=VALUE]` the netlist check and analytic solve; `if_cases.py [--show] [--check]` the LTspice netlists and the committed `sim/if_chain.net` and `sim/if_chain.asc`; the LTspice stage `./run --sim-batch python3 -u analysis/34_if_adc/adc_input_sim.py [--cold] [--jobs N]` (4 jobs at most, cached by the netlist hash in `build/cache/sim/`) and the GUI command `./run --sim-gui ltspice analysis/34_if_adc/sim/if_chain.asc`; `if_chain.py [--show] [--check]`); the noise to the decimated output in dBFS per hertz as built and band-limited (`noise.py`), the range for the required chirp (`range_model.py`), the aliasing and the decimation filter the firmware needs (`decimator.py`, candidates in `data/*.coe`), the headroom at the ADC (`headroom.py [--set NAME=VALUE]`) and the three IF-stage options evaluated and not applied (`options.py`), each `[--show] [--check]` writing `sim/*.json` | `./run tools/build_report.py analysis/34_if_adc [--targets NAME]` | Python nodal and noise models, LTspice through spicelib (`adc_input_sim.py`), `kicad-cli` netlist | [`README.md`](analysis/34_if_adc/README.md) |
| `analysis/35_supply_noise` | the supply ripple and noise that reach the VCO and tune line, the ADC, the mixer pull-ups, the IF amplifier and the reference clock of the 2-RX, what each does in dBFS and at the antenna port, and the PA load step on 5V6 and 5 V (ana-05; finding P5 and the FB4 resonance question): the whole analysis in one command, `./run --native python3 analysis/35_supply_noise/run.py [--check] [--show] [--from NAME] [--set NAME=VALUE] [--whatif LABEL]` (six models in order, no loop, about four minutes, no simulator; a whole run writes `freshness.sha256.json` and `tools/build_report.py` stops on stale data; `--set` is the what-if of `tools/whatif.py`, nothing written, the committed result printed beside the new one: a part of the netlist by refdes for `paths.py` and `effects.py` (`--set C162=1u`, about 45 s), every target of the set for `effects.py` and `loadstep.py` (`--set ambient_max_c=85`), `output_rate_hz` for `effects.py`, `spur_limit_dbm` and `noise_density_dbm_hz` for `compare.py` (`--set spur_limit_dbm=-120` judges the effects against that level)); each model alone with `[--show] [--check] [--set NAME=VALUE]`: `sources.py` (ripple of the three bucks and the 12 V input), `paths.py` (transfer function of each path to each supply pin), `effects.py` (levels in dBFS), `loadstep.py` (the PA load step), `compare.py` (the reference floor and the sweep), `options.py` (options evaluated and not applied), each writing `sim/*.json`; the LTspice stages `./run --sim-batch python3 -u analysis/35_supply_noise/paths_sim.py [--cold] [--jobs N]` and `./run --sim-batch python3 -u analysis/35_supply_noise/loadstep_sim.py [--cold] [--jobs N]` (4 jobs at most, cached by netlist hash) and the GUI command `./run --sim-gui ltspice analysis/35_supply_noise/sim/paths_5V.asc` (one `.asc` per circuit, listed in the runbook) | `./run tools/build_report.py analysis/35_supply_noise [--targets NAME]` | Python nodal models in numpy, LTspice through spicelib, `kicad-cli` netlist | [`README.md`](analysis/35_supply_noise/README.md) |
| `analysis/18_impedance` | the impedance of every RF segment from the board file and JLC's stackups (rf-02), with the report and deck (annotated board images by `kicad-cli pcb export svg`, the impedance tables, the recommendation of stackup and widths, the text for the fab; `tests/test_impedance_report.py`); the extractor (width, length, same-layer ground gap, reference plane and stitching vias per segment of every RF net, both boards) and `zcalc.py` (microstrip Hammerstad-Jensen and grounded coplanar waveguide formulas, checked against KiCad's calculator source) and `stackups.yaml`/`stackups.py` (board-file and JLC06161H-3313 stackups, zcalc checked against every JLC calculator row) and `impedance.py` (impedance, loss, length in wavelengths and a flag per segment on both boards, pad necks, the checks of the LO layer change, the balun legs, U12 and the SMA launch, the recommended widths) with two openEMS runs (`sim_launch.py`, `sim_via.py`, geometry from `sim_geometry.py`) and a CST checklist (`cst_checklist.md`) | `./run tools/build_report.py analysis/18_impedance` (report and deck from the committed data); the data: `./run uv run python analysis/18_impedance/extract.py [--project kicad-1rx]`; `./run uv run python analysis/18_impedance/impedance.py` (after `sim_geometry.py` and the two sims); `./run --sim python3 analysis/18_impedance/sim_launch.py` and `sim_via.py` (openEMS, 1 to 30 min each); `./run uv run python analysis/18_impedance/zcalc.py` prints the three KiCad comparison cases; `./run --native sh analysis/18_impedance/kicad_ref/build.sh` (native only: the Docker image has no g++) rebuilds KiCad's own numbers | Python reader of the board file (no KiCad needed), numpy, matplotlib (images over `kicad-cli pcb export svg`, rasterised with LibreOffice and Ghostscript), g++ for the KiCad reference build, openEMS in `fmcw3-sim` | [`README.md`](analysis/18_impedance/README.md) |
| `analysis/19_schematic_changes` | which schematic changes are applied to both boards, on whose decision, and the Update PCB list | `./run tools/build_report.py analysis/19_schematic_changes` | none (netlist diffs between git states, pcbnew, strict BOM check) | [`README.md`](analysis/19_schematic_changes/README.md) |
| `analysis/20_adc_2rx_apply` | FALLBACK record (par-20; not the board; its power-up part is retired and superseded by `analysis/32_sequencing`): the AD9238 (U8) and RT9013 (U39) applied to the 2-RX schematic at `f9f6565`: thermal, supply rejection, power-up | build from a worktree at `f9f6565` (see its README); not in `build_all.py` | LTspice through spicelib (`./run --sim`), Python thermal and PSRR models, `kicad-cli` | [`README.md`](analysis/20_adc_2rx_apply/README.md) |
| `analysis/22_runbooks` | the index of these analyses, the result of running every runbook command, the known gaps | `./run tools/build_report.py analysis/22_runbooks` | none (reads the runbooks and `run_results.csv`) | [`README.md`](analysis/22_runbooks/README.md) |
| `analysis/30_requirements` | what the 2-RX board must do (requirements REQ-01 to REQ-11 set with the user), the limits derived from them, the board parameter sheet, the findings register, and the capability charts | `./run tools/build_report.py analysis/30_requirements [--targets NAME]`; the data steps: `./run uv run python analysis/30_requirements/capability.py [--targets NAME]` (charts and CSV into `capability/`), `./run uv run python tools/limits.py [--targets NAME] [--table]`, `./run uv run python analysis/30_requirements/render_findings.py [--check]` | none (Python arithmetic over the rf-01 model; `tools/limits.py`) | [`README.md`](analysis/30_requirements/README.md) |
| `analysis/31_power` | the power tree of the 2-RX board from today's netlist: the load on every rail (typical and maximum with datasheet page), the buck ripple and peak against the inductor, the 12 V input budget, the buck operating points (on-time and foldback, ripple ratio, saturation, derated output capacitance, options), the linear regulators U20 to U25 and U39 (input headroom, load, dissipation, derated output capacitance against each stability range), the thermal model (board dissipation and junction temperature of the PA, ADC, FPGA and regulators on the board copper, with the film coefficient the requirement implies; the temperature audit of every fitted BOM line, `temperature_audit.csv` and `local_temperature.csv`; the 12 V input; ana-01, with the report and deck: every check against its limit, findings P1, P2, P4, P6, P9 answered and P10 to P13 added, P14 to P22 added and the numbers of P4, P9 to P12 and T1 restated by ana-12, BP-27 and BP-28 (BP-28 now states the cooling each part needs, not a temperature); the hot-plug circuit of the 12 V input as a SPICE netlist and LTspice schematic (`sim/hotplug_jack.cir`/`.asc`, `sim/hotplug_input.cir`/`.asc`); it replaces `analysis/12_rail_loads` and the power part of `analysis/16_adc_2rx`) | `./run tools/build_report.py analysis/31_power` (report and deck); all the models in order in one command, `./run python3 analysis/31_power/run.py` (about 3 minutes: the loop bucks, regulators, thermal, temperature audit is repeated until its seven files stop changing, the stated iteration of ana-12 step 2, with the FPGA core current in the loop from step 4; electrical corners take the local temperature clamped at the part's rated maximum and report typical, worst over tolerance/supply/ambient, and worst with local temperature); or one by one: `./run python3 analysis/31_power/loads.py --check` then `./run python3 analysis/31_power/bucks.py --check` then `./run python3 analysis/31_power/regulators.py --check` then `./run python3 analysis/31_power/thermal.py --check` then `./run python3 analysis/31_power/temperature_audit.py --check` then `./run python3 analysis/31_power/input12v.py --check` (the 12 V input: derated input capacitance, hot-plug overshoot, reversed and over-voltage adapter, protection options) then `./run python3 analysis/31_power/hotplug_circuit.py --check` (writes the hot-plug `.cir` and `.asc`; `tests/test_hotplug_circuit.py` compares them and integrates the netlist again; the deck's Methods section, `methods.py` called by `figures.py` (ana-10), has one group of slides per evaluation: the schematic crop or board picture of the parts, the diagram of the model, the results and the command that reruns that evaluation alone; `tests/test_power_methods.py`) then `./run python3 analysis/31_power/rail_voltage.py --check` (the rail-voltage table, ana-12 step 3: the output of every rail at the typical value and the three corners against the recommended operating range and absolute maximum of every part on it, with the datasheet page; writes `sim/rail_voltage.json` and `rail_voltage.csv`; crossings are findings P14 to P17; `tests/test_rail_voltage.py`) (after `consumers.py`, `vccint.py`, `currents.py`; `./run --native python3 -I analysis/31_power/thermal.py --geom` re-reads the board) | Python models over the `kicad-cli` netlist and `tools/limits.py`; one simulated circuit, the 12 V hot plug, committed as a SPICE netlist and an LTspice schematic (`./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc`; run in LTspice over the cable range with `./run --sim-batch`, its numbers from `input12v.py`, re-integrated by the test; every model takes `--set` for a what-if, see "What if") | [`README.md`](analysis/31_power/README.md) |
| `analysis/32_sequencing` | how the rails of the 2-RX come up and go down (ana-02): the start-up of each regulator with its bypass capacitor (time constants by hand against the simulation and the datasheet's Figure 24), the order and ramp time of 1V0, 1V8 and 3V3D against DS181 Table 7, the supervisors, VCCO minus VCCAUX, the nine pins of the LTC2292 at power-up and 12 V removal over a corner set, the 100 nF bypass options, and the 1-RX fixes F3a, F4e and the 3V0 enables sized for the 2-RX (evaluated, not applied; rows of the first change list in `port_rows.csv`); findings P3, P23 to P32, N4 to N6; every simulated circuit as a netlist and an LTspice schematic (LTspice reads each one back); it replaces `analysis/15_rx1_powerup` and the power-up part of `analysis/20_adc_2rx_apply` | `./run tools/build_report.py analysis/32_sequencing` (report and deck from the stored results); the board facts: `./run --native python3 analysis/32_sequencing/startup.py --inputs [--check]`; the runs (about 15 min cold, cached by netlist hash): `./run --sim-batch python3 -u analysis/32_sequencing/run.py --full`; a review (two corners, about 15 s): `run.py --review`; one case with what-if overrides: `run.py --case CORNER --set NAME=VALUE` (writes `build/whatif/`); the analytic pre-screen: `./run --native python3 analysis/32_sequencing/timing.py --show`; the schematics: `./run uv run python analysis/32_sequencing/circuits.py [--check]` (`--lib` writes the LP5907 model beside them; `./run --sim-batch python3 -u analysis/32_sequencing/circuits.py --ltspice` has LTspice read each `.asc` back into `sim/ltspice_readback.json`); the audit's added items: `./run --native python3 analysis/32_sequencing/uncovered.py` (by hand) and `./run --sim-batch python3 -u analysis/32_sequencing/uncovered.py --runs` (`sim/uncovered.json`) | LTspice through spicelib in `fmcw3-sim` (`./run --sim`; schematics open with `./run --sim-gui ltspice analysis/32_sequencing/sim/ldo_u23.asc`), Python models, `kicad-cli` netlist | [`README.md`](analysis/32_sequencing/README.md) |

## 5. Simulation and RF tools

Which tool is used for which analysis, and why: [`docs/analysis-tools.md`](docs/analysis-tools.md).
In short:

| Tool | Runs | Used for |
|---|---|---|
| LTspice (ADI), through `spicelib` | `./run --sim` (batch), `./run --sim-gui ltspice` (GUI) | circuits with ADI models, and mixed ADI and TI circuits |
| ngspice | `./run --sim` | TI-only circuits (PSpice mode `ngbehavior=psa`) |
| PSpice for TI | under Wine in `fmcw3-sim`, **not planned (waiting on TI access; was sim-05)** | TI-encrypted models such as the LMR51420 buck |
| openEMS | `./run --sim` | 3D EM fallback and cross-check (SMA launch, vias); used by `analysis/18_impedance` (`sim_launch.py`, `sim_via.py`); the image has no AppCSXCAD viewer, the geometry XML in `analysis/18_impedance/sim/` opens in AppCSXCAD on a host that has it |
| scikit-rf | `./run --sim` | RF cascade and S-parameters |

Every circuit simulated in goals `analysis` and `rf-review` is committed both as a netlist and
as an LTspice `.asc` schematic you can open with `--sim-gui`.

## 6. Software downloads

Installers are listed in [`software/manifest.yaml`](software/manifest.yaml) and stored under
`software/files/`, which is gitignored. Save a download by hand at the `file` path below. Then
run `./run tools/fetch_sources.py --record` to pin its hash, and `--check` to verify it.
[`software/README.md`](software/README.md) has the details.

| Id | What | Link | Account | Save as |
|---|---|---|---|---|
| `adi-ltspice-installer` | LTspice 64-bit Windows installer; the sim image downloads it at build | https://ltspice.analog.com/software/LTspice64.msi | no | `software/files/adi/LTspice64.msi` |
| `ti-pspice-for-ti-installer` | PSpice for TI (Windows), for TI-encrypted models | https://www.ti.com/tool/PSPICE-FOR-TI | TI account | `software/files/ti/pspice-for-ti-installer.zip` |
| `freerouting-2.5.0-jar` | Freerouting v2.5.0 autorouter (GPLv3, Java 25); the tools image downloads it at build and checks its sha256 | https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-2.5.0.jar | no | `software/files/freerouting/freerouting-2.5.0.jar` |
| `freerouting-cli-2.5.0-linux-x64` | Freerouting v2.5.0 native Linux build; in the image but not used (it crashes on this board) | https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-cli-2.5.0-linux-x64.tar.gz | no | `software/files/freerouting/freerouting-cli-2.5.0-linux-x64.tar.gz` |

**Freerouting** (the par-15 routing study, `analysis/16_adc_2rx/route.py`): the `fmcw3-tools`
image has OpenJDK 25 and the jar at `/opt/freerouting/freerouting-2.5.0.jar`, with a wrapper
`freerouting` on PATH (`FREEROUTING_JAVA_OPTS` passes JVM options). Example:
`./run --docker freerouting -de board.dsn -do board.ses --gui.enabled=false`. The analysis exports
the DSN and imports the SES natively with KiCad's `pcbnew` and runs the router through
`./run --docker java -Xmx4g -jar /opt/freerouting/freerouting-2.5.0.jar ...`. In v2.5.0 the
autorouter pass is single-threaded (the thread settings only speed the optimizer, which the study
turns off) and nothing uses a GPU; more cores help by routing several runs at once, which
`route.py` does (A1, A2, A2m and the flexible-placement A2f and A2mf in parallel, about 10 minutes
each). Run it with `./run --native python3 -I analysis/16_adc_2rx/route.py` (`--runs`, `--prep-only`,
`--analyse-only`, `--figures-only`; `--flex-variant N` picks the flexible-placement iteration,
`--explore` writes a variant under `build/route/vN/` and `sim/route_vN.json` without touching
`sim/route.json`, `--merge` updates only the runs named in `sim/route.json`). Freerouting is not
deterministic: the same input can complete differently, so repeat a run before drawing a
conclusion from one. Two router settings matter: nets outside the study go into a
class passed to `--router.autorouter.ignore_net_classes` (the option does nothing for the class
named `kicad_default`), and the router's log counts those ignored nets in its "unrouted" figure,
so completion is read from `kicad-cli pcb drc` on the imported board, not from the log.
`tests/test_docker_freerouting.py` keeps the Dockerfile's URLs and hashes equal to the manifest.

## 7. Tools you run elsewhere

These are GUI-only, licensed or web tools, used by you, mostly on a Windows machine. Where a
checklist exists it says what to enter and what to record back into the repo; the checklists are
in [`docs/gui-tool-checklists.md`](docs/gui-tool-checklists.md). CST Studio Suite and TI WEBENCH
have no checklist yet.

| Tool | Link | Checklist | Used for |
|---|---|---|---|
| CST Studio Suite Learning Edition | already installed on your Windows machine (Dassault Systèmes student licence) | none yet | 3D EM where its size limits allow; `.s2p` results committed, or listed in a manifest if too large |
| ADIsimPLL | the ADIsimPLL page on analog.com (Windows; not verified from here, find the installer on the page) | [ADIsimPLL](docs/gui-tool-checklists.md#adisimpll-adf4158-chirp-pll-review-plan-phase-6-item-4-and-phase-7) | validating the PLL model (sim-03) |
| ADIsimRF | the ADIsimRF page on analog.com (Windows; not verified from here, find the installer on the page) | [ADIsimRF](docs/gui-tool-checklists.md#adisimrf-rf-cascade-review-plan-phase-2) | RF cascade cross-check (rf-01) |
| Saturn PCB Toolkit | https://saturnpcb.com/saturn-pcb-toolkit/ (Windows; Download button opens an email form) | [Saturn PCB Toolkit](docs/gui-tool-checklists.md#saturn-pcb-toolkit-impedance-cross-check-review-plan-phase-3) | impedance hand check (rf-02) |
| TI WEBENCH | https://webench.ti.com (browser, TI account) | none yet | buck cross-check (ana-01) |
| JLCPCB impedance calculator | https://jlcpcb.com/pcb-impedance-calculator (browser) | [JLCPCB impedance calculator](docs/gui-tool-checklists.md#jlcpcb-impedance-calculator-the-fabs-own-reference-browser-user-run) | final trace widths for JLCPCB's stackups (rf-02) |

## 8. Datasheets, models and references

There are three manifests, all read by `tools/fetch_sources.py`:
- [`datasheets/manifest.yaml`](datasheets/manifest.yaml) for datasheets and vendor models;
- [`docs/references/manifest.yaml`](docs/references/manifest.yaml) for papers, app notes and
  books;
- [`software/manifest.yaml`](software/manifest.yaml) for installers.

`./run tools/fetch_sources.py`:
- downloads every public entry;
- prints a to-do list with links for entries behind a form or a login;
- `--check` fails on a missing file, a hash mismatch, or a reference without `verified` items.
  An entry behind a form or login that you have not fetched yet, with no hash pinned, is listed
  as `PENDING` instead of failing; once its hash is pinned, a missing file fails.

Things you fetch by hand: a `direct` download that fails (dead link, blocked host, login wall)
does not stop the run and is not dropped. `fetch_sources.py` prints the failure and records it on
the entry as `fetch_error:` (error text and date). `--check` lists that entry, and any form or
login entry without a file, as `PENDING` until a hash is pinned. Every fetch run regenerates
[`docs/user-fetch.md`](docs/user-fetch.md) (committed): one row per pending item across the
manifests with what it is, the link, the exact path to save it at, why it was not fetched and
the command to run afterwards. Save the file at that path, then run
`./run tools/fetch_sources.py --record`: the hash is pinned, the `fetch_error` cleared and the
row disappears.

Models the analyses need (par-08): `parts/models_needed.csv` has one row per model (refdes, MPN,
kind, the analysis that needs it, why, the `vendor-model` manifest id that satisfies it).
`./run tools/check_models.py` exits non-zero when a row names no manifest entry or an id that does
not exist, or while a row has the MPN `TBD-par-07` and par-07 is done. It prints how many models
are on file (hash pinned), user-fetch (listed in `docs/user-fetch.md`) and none published (the
entry's title says `none published` or `none found` and names the stand-in).

Datasheets through DigiKey (par-06): a datasheet entry with `digikey: <MPN>` and no file is
looked up through the DigiKey Product Information API, the same client and `.env` keys as
`parts/check_digikey.py` (answers cached under the gitignored `parts/cache/digikey/`). The
datasheet URL it returns is tried first (a `//` URL becomes `https://`), then the entry's own
`url`; each download must be a PDF, so an HTML page is refused. Only the API and the links it
returns are used: digikey.com pages are never scraped and nothing logs in.
- `./run tools/fetch_sources.py --from-bom` adds a pending `digikey: <MPN>` entry (kind
  `datasheet`, `commit: no`, file `datasheets/files/digikey/<mpn>.pdf`) for every MPN in
  `parts/out/availability.csv` and `parts/decisions.csv` that no entry covers, generic passives
  included. Run it again and it adds nothing. Entries already pending gain the `digikey:` field.
  It only edits the manifest; a normal `./run tools/fetch_sources.py` then fetches.
- When both the DigiKey link and the maker's URL fail, the entry is pending and its row in
  `docs/user-fetch.md` links the DigiKey product page (the API's `ProductUrl`) and says why the
  download failed. When DigiKey has no exact match for the MPN, the row links the entry's own
  URL (for generated entries a DigiKey search for the MPN). S-parameter and SPICE models are
  rarely hosted there, so those rows only gain the product link.

Adding a source: `./run tools/fetch_sources.py --add URL --id ID --kind KIND --title TEXT
--file datasheets/files/<vendor>/<name>.pdf [--licence TEXT] [--commit yes|no] [--manifest PATH]`
downloads the URL, computes the SHA-256 and appends an entry to `datasheets/manifest.yaml` (or
the manifest you name) with `access: direct`. `--commit` defaults to `no`, which needs a path
under a `files/` directory; use `yes` only when the licence allows redistribution. It refuses an
id that already exists in any manifest and reports a dead link without adding anything.

Every calculation the repo implements itself cites a reference that was downloaded and checked
against the file (page and equation recorded), never from memory. Files are committed only when
their licence allows it.

## 9. Parts and availability

One command groups the BOM from the schematic (read headless, nothing under `kicad/` is
written) and checks every line against DigiKey and the JLCPCB parts library. Columns, match
confidence and how to add keys: [`parts/README.md`](parts/README.md).

- Every command in this section takes `--project DIR` (default `kicad`). `--project kicad-1rx`
  reads the 1-RX project and writes under `parts/out/1rx/` instead of `parts/out/`.
- `./run parts/bom.py [--targets NAME] [--boards N] [--spares N] [--offline] [--check]`:
  writes `parts/out/bom.csv`, `parts/out/availability.csv` (one verdict per line: JLC assemble,
  consign from DigiKey, hand-solder, unresolved) and a JLCPCB BOM and CPL under
  `parts/out/jlc/`. Boards default to `board_quantity` of the target set. `--offline` uses the
  caches only; `--check` exits 1 on a placed part without an MPN. Part numbers come from the
  schematic fields only; `parts/decisions.csv` is no longer merged in (it records why).
- `./run parts/check_digikey.py [--boards N] [--spares N] [--limit K]`: the DigiKey lookup alone.
  Needs `DIGIKEY_CLIENT_ID` and `DIGIKEY_CLIENT_SECRET` in `.env` (never commit it).
- `./run parts/check_jlc.py [--boards N] [--spares N] [--limit K] [--refresh | --offline]`: the
  JLCPCB lookup alone. The first run downloads the parts database (about 190 MB, 830 MB
  unpacked) into the gitignored `parts/cache/jlcpcb/`.
- `./run parts/watch.py [--offline] [--refresh] [--check]`: stock watch for the hard-to-source
  parts listed in `parts/watch.csv` (U8 ADC family and the par-09 consigned lines). Prints JLC
  stock and library type, DigiKey stock, price and lifecycle, and `JLC can place now` when JLC
  stock covers `board_quantity`; writes `parts/out/watch.csv`. `--check` exits 1 on a malformed
  row or a substitute without evidence. Run it before ordering (`--refresh` first for a fresh
  JLC database; `--offline` uses the caches only). A `JLC can place now` line on a `self` row
  means the part the board is designed around is now placeable by JLC: move that line from
  consignment to JLC in the par-09 route, no redesign. On a `substitute` row it only means the
  substitute is in stock: read its `drop_in` and note first, because choosing it is your design
  decision. Details: [`parts/README.md`](parts/README.md#stock-watch-before-ordering).
- `./run parts/sourcing_routes.py [--project kicad] [--boards N] [--live] [--offline | --refresh]
  [--check]` (par-21): the route of every fitted, purchasable line of the 2-RX (the 1-RX is
  shelved), written to `parts/out/routes.csv`: need (refs x `board_quantity`), spares, JLC stock
  (plus what you hold in the JLC library, `parts/inventory.csv`), DigiKey stock, lifecycle, lead
  weeks and the date of each stock figure. Rules, in order: a hand-soldered line (the SMAs) is
  `digikey-direct`; JLC stock at or above need plus spares is `jlc-stock`; else the stock you saw
  in JLC global sourcing, hand-kept in `parts/global_stock.csv` (`date,mpn,stock,where_seen,who`;
  one row per sighting, the newest of an MPN is used, the note shows its date and who and its age
  in days when older than the stock check; first row: U30, 59, 2026-12-08), or else DigiKey stock,
  at or above need plus spares is `global-sourcing` (ordered through JLC global sourcing); else
  `needs-replacement`, with the candidates of `parts/watch.csv` and their stock. A line is flagged
  `at risk` whatever its route when DigiKey calls it not for new designs or obsolete, or when
  DigiKey stock is known and under twice the need. Spares are yours: `parts/spares.csv`
  (`board,mpn,spares,source`, seeded from the list of 2026-12-03 in `docs/par-03-choices.md`); a line
  with no row has none, and the tool never adds a default. DigiKey answers come from the cache
  under `parts/cache/digikey/`; `--live` asks DigiKey (keys in `.env`) for every line the cache has
  no answer for, and caches it (so each line carries DigiKey stock, lifecycle and lead weeks). `--check` validates
  `parts/spares.csv` and `parts/global_stock.csv` only. It also writes the purchase list `parts/out/purchase_list.csv` (per
  line: refs, need, spares, what you hold, quantity to buy, route and source, stock, unit and
  extended price, a `buy now` mark for global-sourcing lines and for JLC-stock lines where JLC is
  the only source and holds under 5 x need plus spares; lines already bought in full are left
  out) and regenerates the table between the purchase-list markers of
  `docs/par-03-choices.md`, with totals per route. `--purchase-only` rebuilds just those two from
  the existing `parts/out/routes.csv`, offline, with no stock check. Both also write the **order
  pack**, a new dated folder `parts/out/orders/<YYYY-MM-DD>/` (`-2` if run again that day; never
  overwritten; `--orders DIR` elsewhere, `--no-orders` to skip): `jlc_global_sourcing.csv` (the
  global-sourcing lines, ready to upload to JLC global sourcing: quantity, MPN, manufacturer, and the
  DigiKey part number to cross-check each line),
  `jlc_prebuy.csv` (JLC-stock lines whose JLC stock is under 5 x the quantity to buy: buy them into
  your JLC parts library now, by LCSC number), `digikey.csv` (the hand-soldered lines, DigiKey
  part numbers) and `order_summary.md` (every line with need, spares, held, stock and price, the
  lines that cannot be ordered, the lines held in full, and the check). The check fails the run
  (exit 1) when a line to buy is missing from its file, has the wrong quantity (need + spares -
  held), lacks a part number or manufacturer, or a global-sourcing quantity exceeds both the DigiKey
  stock and the `parts/global_stock.csv` stock (each source alone, as the route rule).
  Before ordering: `./run parts/sourcing_routes.py --refresh --live --boards N`.
- `./run parts/final_parts.py [--check] [--offline]`: checks the one parts record for both boards
  (`parts/final_parts.csv`, with `parts/inventory.csv`) and writes the tables for
  `analysis/13_parts_final`. `--check` exits 1 when a check fails, among them a changed row whose
  evidence cites datasheet PDFs without a page (`id p.N`). Status `applied` means nothing is left to
  write; a part whose MPN is not in the schematic yet is `decided`, applied by par-04. It also
  checks the decision register `analysis/13_parts_final/decisions.yaml`, which the final parts deck
  and report are built from: every changed row of the CSV is in exactly one item, every ref an item
  names has a row, every item has a summary, a schematic (or the reason for none) and an options or
  analysis slide, every follow-up has its fields, and every source is a manifest id with a page
  (data files have none) or a file in the repo. `--decisions PATH` checks another register.
- `./run --native parts/apply_fields.py [--project DIR ...] [--apply]`: writes the part-number
  fields `MPN`, `Manufacturer`, `DigiKey PN`, `LCSC` (and `Assembly` = `hand-solder` for the parts
  you solder) into the schematic symbols, from the rows of `parts/final_parts.csv` that par-04
  applies, per board (`kicad/` 2-RX, `kicad-1rx/` 1-RX; both by default). Field edits only: a new
  hidden property node is inserted after the symbol's last property and every other byte stays.
  The default is a dry run that prints the diff per ref and writes nothing. `--apply` edits the
  `.kicad_sch` files directly and only when `tools/kicad_ipc.py status` prints `closed` for that
  project (close KiCad first); otherwise it refuses with exit 3. KiCad 10 has no schematic API,
  so there is no IPC path until KiCad 11. Run it with `--native` so the status check reaches the
  host's KiCad.
- `./run parts/availability_report.py [--refresh] [--offline] [--boards N] [--spares N] [--check]`:
  the repeatable availability check for both boards. It reads the fitted rows of
  `parts/final_parts.csv` and `parts/inventory.csv`, works out the need per line (refs per board x
  `board_quantity`, or `--boards`, plus `--spares`, default 2, for parts not in the JLC Basic
  library) and compares it with JLC stock (`jlc-stock`, and `jlc-library` after inventory) or
  DigiKey stock (`jlc-sourcing`, `hand-solder`). Status, worst first (the deck says it in words):
  - `cannot-build` (cannot build): stock is below the refs per board x boards, so the boards
    cannot all be built;
  - `no-spare` (no spare): stock covers the boards but not the spares;
  - `low-margin` (low margin): stock covers the need with less than 3 x need left (was `thin`);
  - `unknown` (no stock data): no data source answered;
  - `ok` (in stock); `no part` for vias, pads and holes.

  Every flagged line prints its fallback. Older snapshots are read with `short` mapped to
  `cannot-build` and `thin` to `low-margin` for the diff. `--refresh` downloads a fresh
  JLC database first, `--offline` uses the caches only, `--check` only validates the inputs (exit 1 on a
  malformed input row or a line with no data source, else 0) and writes no snapshot.
  - Snapshot: a new folder `parts/out/availability/<YYYY-MM-DD>/` per run (`-2` for a second run
    the same day), holding `lines.csv`, `shared.csv`, `summary.json` (counts by status and board),
    `changes.csv` (every status change and every stock move of 20 % or more since the previous
    snapshot, with a column for lines under 100 x need) and `provenance.md`. An earlier snapshot is
    never overwritten.
  - `shared.csv`: every part (by MPN) on both boards whose route is `jlc-stock` or `jlc-library`,
    with the need of each board, the combined need, the stock (JLC stock plus inventory not yet
    counted) and a combined status by the same rules. Both orders draw on the same JLC stock, so a
    part fine for each board alone can be low margin or worse together (the VCO U10).
  - Rerun the report: after a new snapshot, `./run tools/build_report.py
    analysis/14_parts_availability` builds `reports/14_parts_availability.pdf`, `.pptx` and
    `_ppt.pdf` from the latest snapshot, on the CPSL@Duke template: the lines needing a decision
    first, each with its follow-up, then the closest calls, shared stock, lines bought outside JLC
    stock, changes since the previous snapshot, how to rerun, and the appendix of every line.
    `analysis/14_parts_availability/deck_gen.py` and `writeup_gen.py` write `deck.yaml` and
    `writeup.md`; edit `actions.yaml`, never `deck.yaml`.
  - `analysis/14_parts_availability/actions.yaml`: one entry per flagged line (any status but `ok`,
    or `low-margin` or worse in `shared.csv`) holding the words the snapshot cannot give: `title`,
    `why`, `ways`, `closes`, `decision`, `followup_title`, and `fallback` when
    `parts/final_parts.csv` has none. The build fails with the line named when a flagged line has no
    entry, and warns on an entry whose line is no longer flagged (keep it for a later snapshot or
    drop it). To add one, copy an entry of the file, set `key`, `boards` (`[2rx]`, `[1rx]` or both)
    and `refs` as in `lines.csv`, and fill the fields; the header of the file lists every field and
    the `{tokens}` (`{stock}`, `{need}`, `{combined_need}` ...) filled from the snapshot. Write for a
    design review: "bought", "hand-soldered", no second person. `tests/test_availability_deck.py`
    checks that every flagged line has an outline row, a section and a follow-up slide.
  - Lag: the JLC database is a daily snapshot that can lag the live site. Check every flagged JLC
    line on the JLC page before acting; pre-order status is not in the database.
  - It reads stock data only: it never logs in, quotes or orders.
- `./run uv run python parts/check_decisions.py [--bom FILE] [--decisions FILE]`: exits 0 only
  when every placed line of `parts/out/bom.csv` (not DNP, not a pad or via) has a row in
  `parts/decisions.csv`; run `parts/bom.py` first.

## 10. How work is planned and run

Work is planned and run with friday:
- **Goals** in [`docs/goals/`](docs/goals/) are one PR each.
- **Directives** in [`docs/directives/`](docs/directives/) are the reviewable steps, each with a
  `Verify:` command.
- The agent implements a directive on the goal branch `friday/<goal>`, gates it on Verify and
  has it reviewed independently.
- Directives marked `Accept: user` wait for you: `friday accept <id>`, or
  `friday accept <id> --reject REASON`.
- `friday status` shows where everything stands. `friday land --goal <goal>` opens the goal's
  PR into `falcon_development`.

The repo-wide rules every agent follows are in `.claude/friday.json` and
[`CLAUDE.md`](CLAUDE.md).
