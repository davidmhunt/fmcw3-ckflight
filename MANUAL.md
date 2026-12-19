# Workspace manual

How to set up this workspace and use every tool in it. This is the single command reference; each
section links to the detailed spec when there is one. [`README.md`](README.md) summarizes the
board, architecture, and folder map; [`PLAN.md`](PLAN.md) is the plan of record;
[`STATUS.md`](STATUS.md) tracks live state.

The rule: any change that adds, changes, or retires a CLI tool, software download, or `./run` mode
updates this file in the same change. `tests/test_manual.py` and `tests/test_docs_paths.py` fail
when it falls behind.

## 1. Setup

You need Linux, Docker, git, and [uv](https://docs.astral.sh/uv/), plus native KiCad **10.0.5** for
the GUI and the IPC API (not needed for checks, lanes or recording). The `fmcw3-tools` and `fmcw3-sim` images are pinned: apt reads a dated snapshot (`SNAPSHOT_DATE`), and pip packages, downloads and git sources are exact versions with hashes; to move the pin date see [`docker/README.md`](docker/README.md). Step by step (KiCad PPA pin and DigiKey keys):
[`docs/setup.md`](docs/setup.md).

```sh
git clone <this repo> && cd fmcw3-ckflight
cp .env.example .env            # fill in API keys (never commit .env)
./run checks/run_checks.sh      # builds the fmcw3-tools image on first use
./run uv run pytest -q          # full test suite (tests/ + analysis/*/tests/, excludes @pytest.mark.sim)
```

## 2. The `./run` wrapper

Run commands through `./run` so they execute consistently across machines.

| Mode | Runs in | Use it for | Example |
|---|---|---|---|
| `./run <cmd>` | `fmcw3-tools` image if Docker works, else host | everyday commands | `./run checks/run_checks.sh` |
| `./run --docker <cmd>` | `fmcw3-tools` (KiCad 10.0.5, Python, uv, pandoc, XeLaTeX, LibreOffice, OpenJDK 25, Freerouting 2.5.0) | forcing the container; autorouter | `./run --docker kicad-cli version` |
| `./run --native <cmd>` | the host | native KiCad, IPC client, parallel lane.py | `./run --native tools/kicad_ipc.py status` |
| `./run --sim <cmd>` | `fmcw3-sim` (ngspice, LTspice under Wine + `spicelib`, openEMS, scikit-rf) | simulations and `@pytest.mark.sim` tests | `./run --sim python3 -m pytest tests/test_sim_smoke.py -q` |
| `./run --sim-batch <cmd>` | `fmcw3-sim` under virtual display (`xvfb-run -a`) | headless Wine/LTspice batch runs | `./run --sim-batch python3 tests/sim/ltspice_smoke.py` |
| `./run --sim-gui <cmd>` | `fmcw3-sim`, shown on your X11 desktop | GUI tools in the container | `./run --sim-gui ltspice analysis/power/sim/power_tree.asc` |

Notes:
- `--sim-batch` wraps the command in `sh -c 'xvfb-run -a "$@"'` (running `xvfb-run` directly as PID 1 hangs).
- `--sim-gui` grants X11 access only to your user (revoked on exit), passes `--ipc=host` for Wine, supports `SIM_GUI_DPI` (default `144` = 150 %, e.g. `SIM_GUI_DPI=192 ./run --sim-gui ltspice`), and `--print` shows the Docker command without running it.
- Docker modes cache uv/venv in named volumes `fmcw3-tools-uv` and `fmcw3-sim-uv` mounted at `/uvenv`; reset with `docker volume rm fmcw3-tools-uv`.
- Dockerfiles: `docker/Dockerfile` (`fmcw3-tools`) and `docker/Dockerfile.sim` (`fmcw3-sim`, ~25 min first build). Built automatically on first use; details in [`docker/README.md`](docker/README.md). Both images are pinned: apt reads a dated Debian/Ubuntu snapshot (`SNAPSHOT_DATE` in each Dockerfile), `uv`, pip packages and downloads are exact versions with hashes, and `fmcw3-tools` carries KiCad's global library tables (`KICAD_CONFIG_HOME`); `tests/test_docker_pins.py` guards it, and `docker/README.md` says how to move the pin date.

## 3. KiCad: checks, exports and the open project

- **ERC and DRC gate:** `./run checks/run_checks.sh`. Passes when error counts do not exceed
  `checks/baseline.json`, with 0 unconnected items and 0 schematic-parity issues (DRC warning count
  `solder_mask_bridge` jitters by ±1 and is printed, not gated). Re-record with
  `./run checks/run_checks.sh --record` (the pinned Docker image and a native KiCad whose libraries are KiCad 10's, checked with 10.0.9, give the same ERC/DRC counts, so either records; a native install on the 7.0.11 libraries gave 1118 ERC violations).
  Details: [`checks/README.md`](checks/README.md).
- **Projects (`--project DIR`):** `kicad/` is the active **2-RX** design. `kicad-1rx/` is the
  shelved, frozen **1-RX** variant (shelved 2026-12-08; excluded from default tests). `checks/run_checks.sh`,
  `parts/{bom,check_jlc,check_digikey,watch}.py`, and `tools/kicad_ipc.py status` accept
  `--project DIR` (default `kicad`).
- **Batch operations** (ERC, DRC, netlist/PDF exports) run headless via `kicad-cli` (10.0.5) so
  analyses and reports rebuild without opening the GUI.
- **Open-project IPC (`tools/kicad_ipc.py`, run with `--native`):**
  - `./run --native tools/kicad_ipc.py status` — prints `ipc`, `closed`, or `other`. Run before editing anything under `kicad/`.
  - `./run --native tools/kicad_ipc.py show --refs U17 U18 --nets /1V0` — highlights parts/nets in the open GUI.
  - On KiCad 10, live edits are **board-only** and require the Schematic Editor closed (KiCad 10 freezes otherwise). Schematic edits require KiCad closed (no schematic API until KiCad 11). Details: [`docs/kicad-ipc.md`](docs/kicad-ipc.md).

## 4. Reports and analyses

The repo enforces one report flow per pillar (`PLAN.md` Rule 10). Built files in `reports/` are
gitignored and never committed; see [`reports/README.md`](reports/README.md).

### Pillar 3 — Engineering analysis suite (`analysis/<domain>/`, "Board Compiler")

Twelve standalone semantic domains (`power`, `thermal`, `sequencing`, `rf_chain`, `if_adc`,
`supply_noise`, `layout`, `clocks`, `digital_io`, `spurs`, `bringup`, `system`) read the live
`kicad/` netlist via `analysis/_shared/netlist.py`, consume shared specs in `spec/`, publish typed
cross-domain contracts in `analysis/_shared/handover/<owner>.yaml`, and render exclusively through
`tools/cardkit/` (`cards.yaml` → `reports/cards/<domain>/`). Conventions and audit protocol:
[`analysis/README.md`](analysis/README.md) and [`docs/analysis-rubric.md`](docs/analysis-rubric.md).

- **Board compiler (`tools/analyze.py`):**
  `./run uv run python tools/analyze.py [DOMAIN ...] [--all] [--stale] [--check] [--strict-numbers] [--no-placeholders] [--breadth-only] [--no-pdf] [--skip-tests] [--budget SEC] [--jobs N]`
  Single entry point for Pillar 3 domains. Runs each domain's `run.py` in topological waves,
  refreshes `freshness.sha256.json`, validates Rules 2–6, 8, and 9 (hand-over DAG/placeholders,
  `sim/survey.json` + `spec/findings.yaml`, `spec/evaluations.yaml`, `--breadth-only` deep-dive
  guard), exercises `--show`, runs `analysis/<domain>/tests/`, renders evidence cards via
  `tools/cardkit/`, and regenerates `analysis/index.yaml`, [`analysis/INDEX.md`](analysis/INDEX.md),
  and [`docs/evaluations.md`](docs/evaluations.md). `--check` validates within the wall-clock budget
  (1200 s default, a guard against hung runs, not a target to trim analyses for) without writing tracked files. Tested by `tests/test_handover_and_analyze.py`.
- **Evaluations register (`tools/evaluations.py`):**
  Every planned evaluation (`PWR-07`, 86 total) lives in `spec/evaluations.yaml` (edited only on the
  user's decision; never a freshness input, never changed in a lane). Each `coverage.yaml` row names
  what it answers (`answers: [PWR-07]`; a weaker method than planned requires `method_changes: {PWR-07: "why"}`).
  - `./run uv run python tools/evaluations.py` — counts per domain (`planned`, `done`, `flagged`, `not evaluated`).
  - `--check [DOMAIN...]` — validates the register, `answers:` mappings, method compliance, hand-over `consumes`, finding ownership (`answered_by`), `audit.yaml` schema, and generated-file sync.
  - `--write` — regenerates the `<!-- evaluations:begin/end -->` tables in `docs/directives/*.md` and [`docs/evaluations.md`](docs/evaluations.md), the human-readable summary of every domain: how to read it, contents, and per domain its summary (`summary:` in the register's domain header, else the first paragraph of `analysis/<domain>/README.md`), directive, requirements, hand-over reads and publishes, report path, audit, and per evaluation the how, method, findings with severity, status and audit result.
  - `--audits` — requires `analysis/<domain>/audit.yaml` on every populated auditable domain (recording the independent `verifier` check per evaluation).
  - `--complete` — fails while any breadth evaluation remains `planned`. Tested by `tests/test_evaluations.py`.
- **Cross-domain hand-overs (`tools/handover.py`):**
  `./run uv run python tools/handover.py [--check] [--no-placeholders] [--list] [--graph]`
  Validates typed hand-over contracts under `analysis/_shared/handover/*.yaml` (10 publishing physics
  domains; enforces Rule 2 owner-only publishing, Rule 3 placeholder propagation, and Rule 5 strict
  quantity-level + domain-level DAG acyclicity including Option A `power`→`thermal` decoupling).
  Tested by `tests/test_handover_and_analyze.py`.
- **Evidence cards (`tools/render_cards.py`, `tools/cardkit/`):**
  `./run uv run python tools/render_cards.py analysis/power/cards.yaml [--check] [--strict-numbers] [--no-pdf] [--no-freshness] [--strict-freshness] [--out DIR] [--html] [--pptx] [--md]`
  Renders one declarative `cards.yaml` into `reports/cards/<domain>/` (`<domain>_cards.html`,
  `.pptx`, `_ppt.pdf` via LibreOffice, `.md`, `.pdf` via pandoc + XeLaTeX in DejaVu Sans, and
  `.audit.json`). Both PDFs are required outputs (exit non-zero on failure unless `--no-pdf`).
  `--check --strict-numbers` writes nothing and enforces freshness, box/table fit, circuit role
  colours from the live netlist, built-in chart consistency (`waveform`, `bode`, `bars`, `xy`), and
  zero hand-typed numbers (templates `{row:}`, `{data:}`, `{fact:}`, `{expr:}` only, with explicit
  `literal:`/`names:` exemptions). Full schema & chart specification: [`docs/cardkit.md`](docs/cardkit.md).
  A `type: em` visual (or `result: {em: ...}`) draws an openEMS structure or its S-parameters from stored runs, never
  running the solver (`tools/cardkit/emfig.py`; the layout providers are `analysis/layout/sim/em_view.py`).
  Tested by `tests/test_cardkit.py`, `tests/test_cardkit_em.py`, `tests/test_cardkit_fixes.py`, `tests/test_cardkit_agy2.py`, and
  `tests/test_cardkit_and_pdf_guards.py`.
  Every build and every `--check` also runs the report checks of `tools/cardkit/report_checks.py` (`tests/test_cardkit_checks.py`),
  so a failure names the card, slide or table: every evaluation of the domain has a card, text fits its box (an estimate), no
  font is below the 9 pt minimum (deck text and chart text), and no table cell is cut (a part number wider than its column, or a
  cell taller than its row).
- **Step commits (`tools/steps.py`, brd-14):**
  `./run uv run python tools/steps.py --check <id> [--ref lane/<id>]`
  Every step in the directive's `## Steps` has a commit whose subject starts `<id> step N` and whose message carries the trailer line `Directive: <id>`
  (one or more per step; an empty commit counts for a step that changes no files; a lane-landing commit counts for the steps its
  `Lane-step:` lines name). Exit 1 lists each step with no commit. Skipped, with a line saying so, for a directive that is `done`
  and for one that is `approved` or `proposed` with no commits. `--ref` examines a lane branch. `tests/test_architecture.py` runs it
  for every started, awaiting-review or blocked directive. Tested by `tests/test_steps.py`.
- **Earlier domains (`tools/gates.py`, `spec/gates.yaml`):** names the domains (`power`, `layout`, `thermal`) and directives
  finished before the brd-14 checks. The guards on tests, finding sources and audit records skip them. Only the user adds to it.
  `tools/test_guards.py` (every model imported by a test, one `@pytest.mark.handcheck("<EVAL-ID>")` per evaluation that uses nothing
  from the models, no tests on card layout or finding wording) and `tools/finding_sources.py` (typed `sources:` and `as_built:` of a
  finding, checked by `tests/test_findings.py`) are libraries called by those guards, not commands.
- **Audit record (`tools/audit.py`):**
  `./run uv run python tools/audit.py --check <domain>`
  Checks `analysis/<domain>/audit.yaml`: two reviews with different focus (`numbers`, `steps`), each with the rows it sampled and its
  own re-derived values; every gap has a class (`number`, `rating`, `source`, `evidence`, `cosmetic`); a `number`, `rating` or
  `source` gap needs a recorded second round; a `cosmetic` gap names its cardkit note. The file must be valid when present and
  present once the directive is `done` or awaiting review. Schema and procedure: [`docs/analysis-rubric.md`](docs/analysis-rubric.md).
- **Cost per directive (`tools/usage.py`):**
  `./run uv run python tools/usage.py <id> [--record] [--json] [--since ISO] [--until ISO] [--antigravity CONV_ID]`
  Input, cached and output tokens per model and wall clock for a directive, from the Claude Code session transcripts of the machine
  it runs on (it says so when there are none). `--record` writes them with `friday result write <id> --metric`. Antigravity figures
  are best effort and labelled so.
- **The brief for an agent that carries out a directive:** [`docs/lane-brief.md`](docs/lane-brief.md).
- **Whole-board survey (`tools/coverage.py`):**
  `./run uv run python tools/coverage.py analysis/power [--check] [--show [--flagged] [--method M] [--status S]] [--missing] [--build]`
  Validates a domain's `coverage.yaml` against the live `kicad/` netlist (`analysis/_shared/netlist.py`):
  100 % subject coverage (every part/net in one row or exclusion), computed margins/statuses (flagged
  when margin < 3 dB or < 10 %, out of range, no runnable model, or uncertainty > margin), and
  `finding:` / `answers:` traceability. Tested by `tests/test_coverage.py`.
- **Freshness hashes (`tools/freshness.py`):**
  `./run uv run python tools/freshness.py check|write analysis/power`
  Content-based SHA-256 stale-data guard reading `freshness.yaml` and `freshness.sha256.json`
  (checkout/mtime changes never cause false alarms; `--check` fails on stale data). Tested by
  `tests/test_stale_guard.py`.
- **What-if overrides (`tools/whatif.py`):**
  Shared `--set NAME=VALUE` CLI override helper used by domain `run.py` drivers (e.g.
  `./run uv run python analysis/power/run.py --set R47=17.5k` or `--set L5..L7=4.7u`). Changes one
  input (netlist value, limit ID, or target key) for a single run without touching tracked files.
- **Datasheet-plot digitisers of `supply_noise` (`mutool`):**
  `./run --native python3 analysis/supply_noise/sim/digitise.py --write` (regulator supply-rejection curves, writes `sim/curves.json`) and
  `./run --native python3 analysis/supply_noise/sim/digitise_sens.py --write` (gain-against-supply curves, writes `sim/sens.json`).
  They need `mutool` (MuPDF, `apt install mupdf-tools`), which the `fmcw3-tools` image does not carry, so they run `--native`; the
  committed JSON files are what the domain build and its tests read, so the tools are re-run only when a sheet or a figure changes.
- **Start-up oscillogram digitiser of `sequencing` (`mutool`):**
  `./run --native python3 analysis/sequencing/sim/digitise.py` reads the two LD39200 start-up scope figures (st-ld39200-datasheet p13, Figures 23 and 24) and prints the enable-to-90 % times;
  `--check` compares them with the constants of `analysis/sequencing/parts_seq.py` and writes nothing. It needs `mutool` (`apt install mupdf-tools`), which the `fmcw3-tools` image does not carry, so it runs `--native`.
- **Transient drivers of `sequencing` (`ngspice`):**
  `./run python3 analysis/sequencing/sim/{powerup,removal,dip}.py` with `--plan` (list the decks and which results are stored), `--run [CORNER ...]` (run the missing ones, or the named corners, with ngspice and store `sim/<name>/<hash>.json`)
  and `--write-deck` (write the example `.cir` decks next to the drivers). Results are cached by the hash of deck, metadata and the behavioural library, so the domain build (`./run uv run python tools/analyze.py sequencing`) only re-runs a corner whose inputs changed; ngspice is in the `fmcw3-tools` image, so these run in Docker, not `--native`.
- **Findings register (`tools/render_findings.py`):**
  Edit `spec/findings.yaml`, then run `./run uv run python tools/render_findings.py` to regenerate
  [`docs/findings.md`](docs/findings.md). Flags: `--check` (fails when stale), `--list-legacy-paths`
  (lists remaining pre-reset template paths), and `--check-order-gate` (enforces Step 5's zero
  un-dispositioned non-closed findings gate). Severity **A** (damages board or requires rework)
  requires `severity_reason` and sorts first in evidence reports. Tested by `tests/test_findings.py`.
- **Live status snapshot (`tools/render_status.py`):**
  `./run uv run python tools/render_status.py [--check | --print]`
  Regenerates the `<!-- status:begin/end -->` block inside [`STATUS.md`](STATUS.md) from live
  `docs/goals/`, `docs/directives/`, `analysis/index.yaml`, `spec/evaluations.yaml`,
  `analysis/*/audit.yaml`, and `spec/findings.yaml`. Human-written sections in `STATUS.md` are
  untouched. `--check` compares everything; `tests/test_status.py` leaves out the goal rows, which friday
  changes itself, and is skipped inside `.lanes/` worktrees.
- **Target sets & derived limits (`tools/targets.py`, `tools/limits.py`):**
  - `tools/targets.py` loads `spec/targets.yaml` (`design` requirements `REQ-01`..`REQ-11` in
    [`docs/requirements.md`](docs/requirements.md) and open `performance` link-budget placeholders).
    Tested by `tests/test_targets.py`.
  - `tools/limits.py [--targets NAME] [--table]` loads `spec/limits.yaml` and recomputes every
    derived limit from the target set (fails if stored values drift). Tested by `tests/test_limits.py`.
- **Shared drawing, schematic & kit helpers (`tools/pictures.py`, `tools/asc_draw.py`, `tools/analysis_kit.py`):**
  - `tools/pictures.py` renders headless KiCad schematic crops (`sch`), PCB highlight maps (`board`,
    run `--native` or in Docker with `pcbnew`), and netlist circuit diagrams (`circuit`), backed by
    `tools/sch_geom.py`, `tools/board_geom.py`, and `tools/board_locator.py`. Example:
    `./run uv run python tools/pictures.py circuit analysis/power/sim/power_tree.cir out.png`
    (`--group` draws parallel parts of one value as one symbol; `board ... --zoom 12` magnifies a map).
    Tested by `tests/test_pictures.py`.
  - `tools/asc_draw.py` generates and verifies human-readable LTspice `.asc` schematics against
    their `.cir`/`.net` files (`--check`, `--readback` under `--sim-batch`, `--png`, `--stats`; `--ignore-directive REGEX` skips a directive).
    Example: `./run --native uv run python tools/asc_draw.py --check analysis/power/sim/power_tree.asc analysis/power/sim/power_tree.cir`.
    Tested by `tests/test_asc_draw.py`.
  - `tools/analysis_kit.py` (importable module) provides shared `Driver`, corner-search helpers,
    `SimRunner`, and `Constants` (with curve-aware `pypdf` table verification against
    `datasheets/files/`). Tested by `tests/test_analysis_kit.py` and `tests/test_cardkit_and_pdf_guards.py`.

### Pillar 2 — Operational parts decks (`parts/reports/`)

The two operational parts decks keep `tools/build_report.py` + `tools/deck_template.py` (using the
tracked template `tools/templates/CPSL@Duke_Template.pptx`) and output to gitignored `reports/parts/`.

| Folder | What it answers | Rebuild / check commands | Runbook |
|---|---|---|---|
| `parts/reports/decisions` | Record of every 2-RX parts decision (options, sourcing, snapshotted inputs, follow-ups; 1-RX in appendix A2) | `./run tools/build_report.py parts/reports/decisions` · `--check` | [`README.md`](parts/reports/decisions/README.md) |
| `parts/reports/availability` | Stock status for `board_quantity` boards by route, shared stock, and follow-up actions | `./run tools/build_report.py parts/reports/availability` · `--check` | [`README.md`](parts/reports/availability/README.md) |

- **Options for `tools/build_report.py <dir>`:** `--targets NAME`, `--check` (validates references,
  text fit, and `deck.yaml` freshness without mutating tracked files), `--deck-only` (`.pptx` only),
  `--no-pdf` (skip LibreOffice `_ppt.pdf`), `--allow-stale`, `--no-model-check`, `--no-template`.
  Writes `<name>.build.json` stamp alongside the built outputs.
- **Headless board geometry (`tools/board_geom.py`):** dumps KiCad PCB footprints/geometry to JSON
  via `pcbnew` (used by `parts/reports/decisions/figures.py` and `tools/pictures.py`).
- Edit `parts/reports/decisions/decisions.yaml` (and `figures.yaml`) or
  `parts/reports/availability/actions.yaml`—never edit generated `deck.yaml` files by hand.
  Tested by `tests/test_build_report.py`, `tests/test_build_check.py`, `tests/test_par13_deck.py`,
  `tests/test_net_changes.py`, and `tests/test_availability_deck.py`.

## 5. Simulation and RF tools

Tool selection rationale and model coverage: [`docs/analysis-tools.md`](docs/analysis-tools.md).

| Tool | Runs via | Used for |
|---|---|---|
| ngspice | `./run --sim` | DC/AC/transient block testbenches and PSpice-mode (`ngbehavior=psa`) models; shared helpers in `analysis/_shared/sim/spice/` |
| LTspice (ADI, via `spicelib`) | `./run --sim-batch` (headless), `./run --sim-gui ltspice` (GUI) | ADI vendor models and mixed ADI/TI circuits |
| PSpice for TI | **not available** (no TI access) | TI-encrypted models (e.g. LMR51420) are covered by datasheet equations and ngspice/LTspice behavioural models |
| openEMS | `./run --sim` | 3D EM checks (SMA launch, vias, stackup) in `analysis/layout/` (`brd-07`) and Step 5 deep dives |
| scikit-rf | `./run --sim` | RF S-parameter cascades and Touchstone networks (`analysis/rf_chain/`, `brd-04`) |

The layout domain's openEMS runs (LAY-03: `analysis/layout/sim/sma_launch.py`, `analysis/layout/sim/rf_via.py`)
come in two halves, because the `fmcw3-sim` image has no yaml: `./run uv run python analysis/layout/sim/<script>.py --plan`
reads the board and writes every run's parameters to the gitignored `analysis/layout/build/em_jobs/`, then
`./run --sim python3 analysis/layout/sim/<script>.py --run [--only NAME ...] [--threads N]` runs the jobs with no
stored result and stores each in `analysis/layout/sim/em/` (committed, keyed by a hash of its parameters and the
stackup). The domain build only reads them; a changed board or stackup shows as "EM run not cached".

Every SPICE circuit simulated in Pillar 3 is committed as both a `.cir` netlist and a readable
LTspice `.asc` schematic you can open directly with `./run --sim-gui ltspice <file.asc>`.

## 6. Software downloads

Installers are listed in [`software/manifest.yaml`](software/manifest.yaml) and stored under
gitignored `software/files/`. Save manual downloads at the `Save as` path, then run
`./run tools/fetch_sources.py --record` to pin SHA-256 hashes and `--check` to verify them.
Details: [`software/README.md`](software/README.md).

| Id | What | Link | Account | Save as |
|---|---|---|---|---|
| `adi-ltspice-installer` | LTspice 64-bit Windows installer; `fmcw3-sim` downloads it at build | https://ltspice.analog.com/software/LTspice64.msi | no | `software/files/adi/LTspice64.msi` |
| `ti-pspice-for-ti-installer` | PSpice for TI (Windows), for TI-encrypted models | https://www.ti.com/tool/PSPICE-FOR-TI | TI account | `software/files/ti/pspice-for-ti-installer.zip` |
| `freerouting-2.5.0-jar` | Freerouting v2.5.0 autorouter (GPLv3, Java 25); `fmcw3-tools` downloads and verifies sha256 at build | https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-2.5.0.jar | no | `software/files/freerouting/freerouting-2.5.0.jar` |
| `freerouting-cli-2.5.0-linux-x64` | Freerouting v2.5.0 native Linux build (in image, unused: crashes on this board) | https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-cli-2.5.0-linux-x64.tar.gz | no | `software/files/freerouting/freerouting-cli-2.5.0-linux-x64.tar.gz` |

**Freerouting usage:** the `fmcw3-tools` image ships `/opt/freerouting/freerouting-2.5.0.jar` with
wrapper `freerouting` (`FREEROUTING_JAVA_OPTS` sets JVM flags, e.g.
`./run --docker freerouting -de board.dsn -do board.ses --gui.enabled=false`). Completion should
always be verified via `kicad-cli pcb drc` on the imported board, not the router log. Tested by
`tests/test_docker_freerouting.py`.

## 7. Tools you run elsewhere

GUI-only, licensed, or browser tools run by you (mostly on Windows). Where a checklist exists it
specifies inputs and what to record back into the repo:
[`docs/gui-tool-checklists.md`](docs/gui-tool-checklists.md).

| Tool | Link | Checklist | Used for |
|---|---|---|---|
| CST Studio Suite Learning Edition | already installed on your Windows machine (student licence) | none yet | 3D EM cross-checks where size limits allow (`.s2p` committed or manifested) |
| ADIsimPLL | analog.com ADIsimPLL page (Windows) | [ADIsimPLL](docs/gui-tool-checklists.md#adisimpll-adf4158-chirp-pll-review-plan-phase-6-item-4-and-phase-7) | PLL loop & phase-noise cross-check (`brd-08` / Step 5) |
| ADIsimRF | analog.com ADIsimRF page (Windows) | [ADIsimRF](docs/gui-tool-checklists.md#adisimrf-rf-cascade-review-plan-phase-2) | RF cascade cross-check (`brd-04`) |
| Saturn PCB Toolkit | https://saturnpcb.com/saturn-pcb-toolkit/ (Windows) | [Saturn PCB Toolkit](docs/gui-tool-checklists.md#saturn-pcb-toolkit-impedance-cross-check-review-plan-phase-3) | transmission-line & via hand check (`brd-07`) |
| TI WEBENCH | https://webench.ti.com (browser, TI account) | none yet | LMR51420 buck cross-check (`brd-01` / Step 5) |
| JLCPCB impedance calculator | https://jlcpcb.com/pcb-impedance-calculator (browser) | [JLCPCB impedance calculator](docs/gui-tool-checklists.md#jlcpcb-impedance-calculator-the-fabs-own-reference-browser-user-run) | fab stackup `JLC06161H-3313` trace widths (`brd-07`, `docs/references/jlc-impedance-2026-12-15.md`) |

## 8. Datasheets, models and references

Three manifests are managed by `tools/fetch_sources.py`:
- [`datasheets/manifest.yaml`](datasheets/manifest.yaml) — datasheets and vendor SPICE/S-parameter models;
- [`docs/references/manifest.yaml`](docs/references/manifest.yaml) — papers, app notes, and books;
- [`software/manifest.yaml`](software/manifest.yaml) — tool installers.

Commands:
- `./run tools/fetch_sources.py` — downloads public entries, looks up `digikey: <MPN>` PDFs via the
  DigiKey API (keys in `.env`, cached in gitignored `parts/cache/digikey/`), records `fetch_error:`
  on failures, and regenerates [`docs/user-fetch.md`](docs/user-fetch.md) with every manual item
  needed.
- `./run tools/fetch_sources.py --record` — pins SHA-256 hashes for manually saved files and clears
  their `docs/user-fetch.md` rows.
- `./run tools/fetch_sources.py --check` — fails on missing pinned files, hash mismatches, or
  unverified references (`PENDING` items without hashes are reported, not fatal).
- `./run tools/fetch_sources.py --from-bom` — adds pending `digikey: <MPN>` datasheet entries for
  BOM parts not yet in the manifest.
- `./run tools/fetch_sources.py --add URL --id ID --kind KIND --title TEXT --file datasheets/files/<vendor>/<name>.pdf [--licence TEXT] [--commit yes|no] [--manifest PATH]` — downloads, hashes, and appends a new direct source.
- `./run tools/check_models.py` — verifies every row in `parts/models_needed.csv` resolves to a
  manifest entry (`datasheets/manifest.yaml`) and summarizes on-file, user-fetch, and none-published
  stand-ins. Tested by `tests/test_models.py` and `tests/test_sources.py`.

## 9. Parts and availability

Headless BOM extraction and availability/sourcing checks on the active **2-RX** schematic (`kicad/`;
`--project kicad-1rx` still works for the frozen 1-RX variant, writing under `parts/out/1rx/`).
Column definitions and API setup: [`parts/README.md`](parts/README.md).

- `./run parts/bom.py [--project DIR] [--targets NAME] [--boards N] [--spares N] [--offline] [--check]`:
  extracts `parts/out/bom.csv`, `parts/out/availability.csv`, and JLCPCB BOM/CPL under
  `parts/out/jlc/`. Part numbers come strictly from schematic fields; `--check` fails on any placed
  part missing an MPN.
- `./run parts/check_digikey.py [--project DIR] [--boards N] [--spares N] [--limit K]`:
  DigiKey API lookup alone (uses `DIGIKEY_CLIENT_ID` / `DIGIKEY_CLIENT_SECRET` from `.env`).
- `./run parts/check_jlc.py [--project DIR] [--boards N] [--spares N] [--limit K] [--refresh | --offline]`:
  JLCPCB library lookup alone (first run downloads ~190 MB / ~830 MB unpacked into gitignored
  `parts/cache/jlcpcb/`).
- `./run parts/watch.py [--project DIR] [--offline] [--refresh] [--check]`:
  checks hard-to-source parts in `parts/watch.csv` against JLC and DigiKey stock and writes
  `parts/out/watch.csv`; flags `JLC can place now` when JLC stock covers `board_quantity`.
- `./run parts/sourcing_routes.py [--project kicad] [--boards N] [--live] [--offline | --refresh] [--purchase-only] [--check]`:
  computes per-line sourcing routes (`jlc-stock`, `global-sourcing`, `digikey-direct`,
  `needs-replacement`) into `parts/out/routes.csv` and `parts/out/purchase_list.csv` using
  `parts/inventory.csv`, `parts/spares.csv`, and `parts/global_stock.csv`; updates the purchase
  table in [`docs/par-03-choices.md`](docs/par-03-choices.md); and writes a dated order pack
  (`jlc_global_sourcing.csv`, `jlc_prebuy.csv`, `digikey.csv`, `order_summary.md`) under
  `parts/out/orders/<YYYY-MM-DD>/` (never overwrites earlier packs; `--orders DIR` writes it elsewhere,
  `--no-orders` skips it). Before ordering:
  `./run parts/sourcing_routes.py --refresh --live --boards N`.
- `./run parts/final_parts.py [--check] [--offline] [--decisions PATH]`:
  validates `parts/final_parts.csv`, `parts/inventory.csv`, and
  `parts/reports/decisions/decisions.yaml` (every changed row covered, datasheet page citations
  present) and writes tables for the decisions deck.
- `./run --native parts/apply_fields.py [--project DIR ...] [--apply]`:
  dry-run by default; `--apply` writes `MPN`, `Manufacturer`, `DigiKey PN`, `LCSC`, and `Assembly`
  fields into `.kicad_sch` files only when `tools/kicad_ipc.py status` reports `closed`.
- `./run parts/availability_report.py [--refresh] [--offline] [--boards N] [--spares N] [--check]`:
  creates a non-overwriting dated snapshot under `parts/out/availability/<YYYY-MM-DD>/` (`lines.csv`,
  `shared.csv`, `summary.json`, `changes.csv`, `provenance.md`) with statuses `cannot-build`,
  `no-spare`, `low-margin`, `unknown`, `ok`. Rebuild the deck afterwards via
  `./run tools/build_report.py parts/reports/availability` (edit
  `parts/reports/availability/actions.yaml` for flagged lines, never `deck.yaml`). Remember JLC's
  database snapshot can lag the live site; verify flagged lines on jlcpcb.com before ordering.

## 10. Planning, history and parallel lanes

Work is planned and executed with `friday`:
- **Live goals** in [`docs/goals/`](docs/goals/) (`analysis-breadth.md`, `build.md`) are one PR each.
- **Live directives** in [`docs/directives/`](docs/directives/) (`brd-01`..`brd-13`, `par-05`, `par-18`, `par-19`) are reviewable steps with a `Verify:` gate; `Accept: user` items wait for `friday accept <id>` (or `--reject REASON`).
- **History:** finished, superseded, and shelved goals, directives, plans, and audits live in
  `docs/history/` (indexed in [`docs/history/README.md`](docs/history/README.md)).
- `friday status` shows live directive state; `friday land --goal <goal>` opens the goal's PR into
  `falcon_development`.

**Parallel lanes (`tools/lane.py`, run natively):** `friday` runs one directive at a time in the
main checkout, so parallel Step 4 breadth waves are drafted in temporary git worktrees under
gitignored `.lanes/<id>` on local branches `lane/<id>`. Run `./run --native uv run python tools/lane.py <command>`
(inside a lane, `./run` works normally including Docker). The domain gate that `check` and `land` run in the lane goes through the lane's own `./run` (Docker when available, the host otherwise), so lanes work on a machine without native KiCad, while lane.py itself runs `--native`.

| Command | What it does |
|---|---|
| `new brd-08` | opens `.lanes/brd-08` on `lane/brd-08` with its own copy of datasheets (~210 MB); `--early` skips waiting on earlier waves and their open lanes |
| `status` | lists active lanes; `--strict` exits 1 while any lane exists (run at wave end) |
| `check brd-08` | verifies the lane changed only files it owns (`analysis/<domain>/`, its hand-over, `spec/findings.yaml`, `datasheets/manifest.yaml`, and generated files), then runs the domain's gate in the lane (`analyze.py --check --breadth-only --strict-numbers`, the domain tests, `evaluations.py --check <domain>`); the only failure it lets through is a new finding of the lane's prefix that no evaluation names yet, printed as the landing to-do |
| `sync brd-08` | merges the main checkout's branch into the lane (resolving conflicts there) and refreshes generated files |
| `land brd-08` | after `friday start brd-08`: refuses a lane whose branch fails `tools/steps.py --check`, squashes the lane onto the main checkout as one commit with a `Lane-step: N <sha> <subject>` line per step, regenerates shared outputs, and copies new datasheets/run notes back |
| `clean` | removes landed lanes whose directive is `done` |
| `drop brd-08` | removes a lane (refuses while unsaved work exists unless `--discard` is passed) |

Wave order is read dynamically from the `## Waves` table in [`docs/goals/analysis-breadth.md`](docs/goals/analysis-breadth.md).
Lane ownership rules are in [`PLAN.md`](PLAN.md) §5 Step 4 ("Lanes"); tested by `tests/test_lane.py`.

Repo-wide agent rules live in `.claude/friday.json` and [`CLAUDE.md`](CLAUDE.md).
