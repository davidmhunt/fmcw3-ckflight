# fmcw3-ckflight plan

**As of 2026-12-15.** The plan of record. It replaces the pre-reset plan of 2026-12-13 (`docs/history/PLAN-2026-12-13.md`), whose phases and open analysis directives (`ana-06`–`ana-09`, `ana-11`, `par-19`) it supersedes.

- **PLAN.md** (this page): what we are building, the repository architecture, the rules, the order of work, and every gate before an order.
- **STATUS.md**: day-to-day state across goals, what is waiting on whom, and what runs next.
- **`docs/goals/`, `docs/directives/`**: executable Friday goals and directives (used from Step 4 onward).
- **`docs/requirements.md`** (REQ-01 to REQ-11), **`docs/findings.md`** (rendered from `spec/findings.yaml`), **`docs/board-changes.md`** (every schematic/board change and its evidence), **`docs/par-03-choices.md`** (part choices and purchases).

---

## 1. Project Scope & Order Gate

Review and rebuild the upstream FMCW3 board (`ckflight/FMCW3-Kicad`, 5.8 GHz FMCW radar, XC7A100T Artix-7) for our use: parts bookkeeping, a complete auditable engineering review, and a small set of targeted schematic/layout changes. It is not a redesign.

| Item | Current Baseline |
|---|---|
| **Active board** | **2-RX** (`kicad/`): two receive chains, **LTC2292IUP#PBF** ADC (with LP5907 at U39; AD9238 kept in history as fallback). **1-RX (`kicad-1rx/`) is shelved and frozen.** |
| **Quantity** | **4 boards** (updated 2026-12-14 to match parts orders) |
| **Fab & assembly** | KiCad 10; JLCPCB 6-layer fabrication and assembly; SMAs (`CONSMA003.062`) hand-soldered |
| **Sourcing rule** | Buy from JLC stock or, where JLC is short, through JLC global sourcing from DigiKey stock ordered early. Replace a part only when neither has it or the design requires the change. |
| **Core requirements** | Band **5.60–5.90 GHz** (REQ-01); IF **20 kHz–2 MHz** with 3 MHz stretch (REQ-02); **5 MSPS/ch** decimated / 8 MSPS stretch (REQ-03); TX **24.4 dBm** at SMA (REQ-04); ambient **0–70 °C** with -40–85 °C goal (REQ-05); **12 V ±5 %** (REQ-06); board outline may grow **10–20 mm** per non-SMA edge (REQ-07). Range, antennas, and chirp stay in the user's link budget. |
| **Order gate** | Breadth and depth analyses accepted → schematic change pass applied → full analysis suite re-run green → outline resize & single 2-RX layout pass → post-layout layout/ERC/DRC checks → 2-RX fab package (new path, never `production/`) + all sourced parts in hand. |
| **Firmware** | Separate repo (`davidmhunt/fmcw3-ckflight-fw`); `docs/firmware-requirements.md` is the hand-off. |

---

## 2. Architecture: Three Clean Pillars & the "Board Compiler"

The repository separates cleanly into three pillars:

1. **Pillar 1 — Environment, KiCad & Simulation Tooling (`docker/`, `software/`, `checks/`, `datasheets/`, `tools/`, `./run`):** Pinned KiCad 10.0.5, LTspice under Wine (`--sim-batch` / `--sim-gui`), ngspice, openEMS, scikit-rf, ERC/DRC gate, KiCad IPC client, and **`tools/cardkit/`** (the single declarative evidence-card renderer for analyses).
2. **Pillar 2 — Parts, Datasheets & Sourcing (`parts/`, `parts/reports/`):** Schematic BOM extraction, DigiKey + JLCPCB + global-sourcing stock checks, inventory, purchase lists, order packs, and the two operational parts decks (`decisions` and `availability`).
3. **Pillar 3 — Engineering Analysis Suite (`spec/`, `analysis/`):** Rebuilt from scratch in clean, standalone domain folders rather than patched in place. Analyses run in three stages — **Prototype → Breadth → Depth** — and operate like a **compiler for the board**: after any schematic edit, one command reports what became stale and re-checks the board.

### Target Directory Layout

```text
fmcw3-ckflight/
├── kicad/                          # Active 2-RX KiCad 10 project (frozen during analysis)
├── kicad-1rx/                      # Shelved 1-RX project (frozen; excluded from default tests)
├── checks/                         # ERC/DRC gate & baseline
├── production/ & legacy/           # Frozen upstream fab & historical exports (never edit in place)
├── datasheets/ & docker/ & software/ & run
├── spec/                           # Board-level specs & frozen external inputs (data only)
│   ├── targets.yaml                #   REQ-01..11 parameters (board_quantity: 4)
│   ├── limits.yaml                 #   Derived pass limits
│   ├── findings.yaml               #   Single findings, decisions & proposed-changes register
│   ├── board_parameters.yaml       #   Board link-budget parameters
│   ├── chirp.yaml                  #   As-built & planning chirp definitions (one source)
│   ├── regulatory.md               #   Cited ISM/band regulatory texts (from old 30_requirements)
│   └── firmware/                   #   Tracked extracts from fw cb7f097 (fir20.coe, fir_hpf_400khz_gain16.coe, XCI metadata)
├── parts/                          # Pillar 2: BOM, stock checks, routes, inventory, orders
│   └── reports/
│       ├── decisions/              #   2-RX parts decisions deck (was analysis/13_parts_final)
│       └── availability/           #   2-RX availability & buying deck (was analysis/14_parts_availability)
├── tools/                          # Pillar 1: cardkit, coverage, freshness, drawing, KiCad IPC, render_findings, analyze.py
│   └── templates/                  #   CPSL@Duke_Template.pptx (tracked)
├── analysis/                       # Pillar 3: Canonical 2-RX engineering analyses ONLY
│   ├── INDEX.md / index.yaml       #   Domain map & stage status (generated by analyze.py)
│   ├── _shared/                    #   THE ONLY code & data an analysis may read outside itself and spec/
│   │   ├── netlist.py              #     Headless kicad/ netlist loader (cached by schematic hash)
│   │   ├── board.py                #     Part positions, footprints & ratings
│   │   ├── parts/                  #     Datasheet constants with sheet+page, one file per part family
│   │   ├── sim/                    #     Shared simulation building blocks (cache.py, spice/ regime libs & runner, rf/ Touchstone & EM helpers)
│   │   ├── rf_nets.yaml            #     2-RX RF net & stage list
│   │   ├── corners.yaml            #     Shared varied parameters, ranges, sources & placeholders
│   │   └── handover/<owner>.yaml   #     Published cross-domain contracts (one file per owning domain)
│   ├── power/  thermal/  sequencing/  rf_chain/  if_adc/  supply_noise/
│   ├── clocks/  digital_io/  spurs/  layout/
│   └── system/                     #   Requirement compliance, board parameters, ranked depth backlog
├── docs/                           # Requirements, findings.md, board-changes, rubric, goals/, directives/, history/
├── reports/                        # Gitignored outputs: reports/cards/<domain>/, reports/parts/{decisions,availability}.*
├── tests/                          # Tools, parts, KiCad, architecture & doc-path tests
└── archive/                        # Temporary porting reference (old 00–35 & 54 retired tests) — deleted at end of Step 4
```

### Uniform Per-Domain Layout (`analysis/<domain>/`)

```text
README.md           question, scope, hand-overs consumed/published, check & GUI commands, what-if examples
coverage.yaml       netlist-driven 100 % subject coverage (every part, rail, net & interface accounted for)
survey.py           thin breadth assembler: loads inputs, calls models/, builds views, writes sim/survey.json + handover/<domain>.yaml
models/             pure, independently testable physics modules (one per sub-topic; function(netlist, corners, ...) -> data)
views.py            presentation tables & summaries for cards.yaml (strictly separated from physics)
diagrams.py         KiCad schematic crops (tools/pictures.py) + netlist-derived connection diagrams -> build/fig/
run.py              thin CLI via analysis_kit (--check, --survey, --deep, --set NAME=VAL, --show)
sim/                committed breadth block testbenches (.cir, .asc, EM scripts) and results (survey.json, deep/*.json)
deep/<topic>/       populated ONLY during Step 5 Depth (plus Step 2's power/deep/headroom/): physics + specialized sims (.cir/.asc/EM)
cards.yaml          presentation manifest ONLY (rendered by cardkit -> HTML, PPTX+PDF, MD+styled XeLaTeX PDF, audit.json)
freshness.yaml      SHA-256 input/output manifest (+ freshness.sha256.json)
tests/              co-located physics, model-unit, coverage & card tests (never write tracked files)
build/              gitignored scratch (.raw caches, crops, generated diagrams)
```

---

## 3. Rules of the Analysis Suite

Every rule below has an explicit enforcement path: **10 of 12** are enforced automatically by `pytest` (`tests/test_architecture.py`, `tests/test_docs_paths.py`) and `./run tools/analyze.py --check`, and the remaining **2** engineering-judgment checks are enforced by the read-only `verifier` against `docs/analysis-rubric.md`.

| # | Rule | Requirement | Enforced By |
|---|---|---|---|
| **1** | **Stand alone** | `analysis/<x>/` reads/imports only itself, `analysis/_shared/`, `spec/`, `parts/out/` outputs, and `tools/`. `tools/` never imports any `analysis/<x>/`. | **Auto** — `tests/test_architecture.py` (AST import & path-literal scan; Step 1) |
| **2** | **One hand-over file per owner** | Any result another domain needs is published in `analysis/_shared/handover/<owner>.yaml` with value, unit, case, validity range, and producer hash (Appendix A). Parallel agents never edit the same hand-over file; consumers read the published value and never re-run the owner's model. | **Auto** — `tools/handover.py` + `tests/test_architecture.py` (schema, `owner == stem`, `freshness.yaml` output ownership; Step 2) |
| **3** | **Placeholders + convergence** | Until an owner publishes, its hand-over carries frozen values from `archive/` tagged `placeholder: true`; every row computed from one says so. Breadth ends with one convergence pass replacing all placeholders. | **Auto** — `tools/handover.py` (placeholder propagation check) + `tools/analyze.py --check --no-placeholders` (required at `brd-11`; Step 2) |
| **4** | **Stale is an error** | A changed schematic, spec, or hand-over marks downstream consumers stale (`./run tools/analyze.py --stale`); `--check` fails on stale data and nothing re-runs silently. | **Auto** — `tools/analyze.py --check` via `tools/freshness.py` SHA-256 hashes (also invoked by `pytest`; Step 2) |
| **5** | **No loop between power and thermal** | `power/` evaluates FPGA static current at its rated 100 °C junction (DS181 p3) and publishes dissipation; `thermal/` runs in one pass and fails its check if the predicted FPGA junction exceeds that bound. | **Auto** — hand-over DAG cycle check in `tools/handover.py` + `analysis/thermal/tests/` bound assertion (`Tj_max <= 100 °C`; Step 2 / `brd-02`) |
| **6** | **One fast command** | `./run tools/analyze.py <domain>` runs survey, tests, and card render in **~1 minute** (simulations cached by input hash); `--all` runs independent domains in parallel; `--check` validates without writing tracked files. | **Auto** — `tools/analyze.py --check` wall-clock budget (`<= 60 s`) + `git status --porcelain` cleanliness check (Step 2) |
| **7** | **Port and re-check at breadth** | New domain folders start empty. Survey-level models port from `archive/` only after re-checking against their datasheet/schematic source — no bulk copying. | **Auto + Verifier** — `tests/test_architecture.py` forbids any import/path reference to `archive/` from `analysis/` (Step 1); `verifier` checks datasheet/schematic re-verification against `docs/analysis-rubric.md` |
| **8** | **Deep dives are new work** | Every deep dive in Step 5 derives from the new breadth models rather than porting legacy deep-dive folders from `archive/`. | **Auto + Verifier** — `tests/test_architecture.py` asserts `analysis/<domain>/deep/` stays empty during Step 4 (except Step 2's `power/deep/headroom/`) and requires `raised_by: <finding-ID>` in Step 5 (Step 2); `verifier` confirms new derivation vs. legacy copy |
| **9** | **Breadth flags and stops** | A breadth row is flagged when its worst-case margin is **< 3 dB** or **< 10 %**, it is out of range, it has no runnable model, or its uncertainty exceeds its margin. Flagged rows get a finding ID in `spec/findings.yaml` and are deferred to Depth — never chased during Breadth. | **Auto** — `tools/analyze.py --check` validates every `sim/survey.json` row meeting a flag criterion carries `needs_depth: true` and a valid `finding:` ID in `spec/findings.yaml` (Step 2) |
| **10** | **One report flow per pillar** | All engineering analyses render exclusively through `tools/cardkit/` (`cards.yaml`). The two operational parts decks keep `tools/build_report.py` and `docs/design-review-decks.md`. | **Auto** — `tests/test_architecture.py` enforces `cards.yaml` only in `analysis/<domain>/` (forbidding `writeup.md`, `deck.yaml`, `deck_gen.py`, `build_report`/`deckkit`/`deck_template`) and forbids `cardkit` imports in `parts/reports/` (Step 1) |
| **11** | **Tests never write tracked files** | No test mutates tracked files; simulator smoke tests carry `@pytest.mark.sim` and stay out of the fast default `pytest` run. | **Auto** — session-scoped `pytest` guard checking `git diff --name-only` before/after + `pyproject.toml` `addopts = "-m 'not sim'"` + `tests/test_architecture.py` checking simulator-calling tests carry `@pytest.mark.sim` (Step 1) |
| **12** | **Docs move with the change** | Any commit that moves, renames, or retires a file updates live docs in the same commit. | **Auto** — `tests/test_docs_paths.py` fails on broken paths in live docs (Step 1) |

### Breadth vs. Depth Contract

| Dimension | Breadth (Step 4) | Depth (Step 5) |
|---|---|---|
| **Coverage** | 100 % of domain's subject, selected from the live KiCad netlist | Only the flagged rows selected by the user from the Breadth backlog |
| **Method** | Datasheet arithmetic, S-parameter cascade, compact behavioural screening, and fast shared-model SPICE cross-checks (e.g. `ngspice` DC/corner tree) where applicable | Full LTspice transient/AC sweeps, openEMS 3D EM, Monte Carlo, trade studies |
| **Auditability** | Limit with datasheet + page + type; typical & worst with corner; model validity range (clamped values read *"at least X"*, never bare clamp); status | Same, plus an independent hand-calculation physics test and an external anchor (hardware, eval board, or limiting case) |
| **When something fails** | Flag (`finding: <ID>`, `needs_depth: true`), explain the issue + short recommended `next_step:`, and **stop** | Add `deep/<topic>/` + `kind: deep_dive` card (`raised_by:`) + specialized simulation & evaluated fix options (none applied) |
| **Output** | Compact breadth deck, HTML & styled PDF: scope, Decisions/Gaps summary, KiCad/netlist diagrams, LaTeX equations, survey tables, next steps | Full `32_sequencing`-grade evidence deck, HTML & styled PDF (KiCad/SPICE/EM circuits, waveforms, options, decisions) |

---

## 4. Order of Work

Steps 0–3 run **interactively with the user** on a dedicated `reset` branch so layout, cleanup, and prototype style converge quickly. The **Friday harness** takes over at Step 4 (`analysis-breadth`) and Step 5 (`analysis-depth`).

| Step | Milestone | Mode / Branch | Gate ("Done When") |
|---|---|---|---|
| **0** | Join parts fork, close `parts` & `rf-review`, land clean base | Interactive (`friday/analysis` → `falcon_development`) | `par-20`, `par-21`, `par-22` accepted; single PR merged into `falcon_development`; tag `pre-reset-2026-12-14`; `PLAN.md` replaced; `board_quantity: 4` |
| **1** | Repo clean-up, Pillar 2 reorg, Pillar 1 polish | Interactive (`reset`, 1 commit per move) | Target layout live with empty domain folders; `parts`, `cardkit`, architecture & doc-path tests all green; Docker `xelatex` built |
| **2** | Prototype vertical slice (`analysis/power/` rail voltage + P10) | Interactive (`reset`, **2 user gates**) | Gate A (breadth cards) & Gate B (P10 deep-dive card) accepted; `tools/analyze.py` & `docs/analysis-rubric.md` locked; `<60 s` check proven |
| **3** | Hardening, settle rules & live docs; merge `reset` | Interactive (`reset` → `falcon_development`) | Step 2 audit-prevention guards landed, `verifier` calibrated, `CLAUDE.md`, `MANUAL.md`, `.claude/friday.json`, `analysis/README.md`, `STATUS.md`, `PLAN.md` match prototype; `reset` merged |
| **4** | **Breadth** (Friday goal `analysis-breadth`) | Friday (10 standalone domains + `system`) | Every domain audited per-directive against `docs/analysis-rubric.md`; placeholders converged; cross-domain consistency & ranked Depth Backlog accepted; `archive/` deleted |
| **5** | **Depth** (Friday goal `analysis-depth`) | Friday (scoped to user-selected backlog) | Targeted evidence decks, `docs/firmware-requirements.md`, and Schematic Change List #1 accepted |
| **6** | **Changes → Re-check → Build** | Friday + KiCad GUI | Approved schematic edits applied (`changes`) → `analyze.py --all` green → single outline resize & layout pass, post-layout checks, ordering BOMs, 2-RX fab package (`build`) |

---

## 5. Detailed Step Checklists

### Step 0: Parts Close-Out & Clean Base

The parts work forked at `e980d6f` (2026-12-08): `origin/friday/parts` holds 18 commits of `par-22` (2-RX-only decks 13 & 14, `parts/global_stock.csv`, `net_changes.py`, U30 FPGA purchase), while `friday/analysis` holds uncommitted 2026-12-14 4-board ordering work touching the same 10 files.

- [x] Commit today's uncommitted 2026-12-14 order work (`parts/`, `STATUS.md`, `MANUAL.md`, `docs/par-03-choices.md`, decks 13/14, `tests/test_sourcing_routes.py`, `parts/out/availability/2026-12-14/`, `parts/out/orders/`).
- [x] Merge `origin/friday/parts` into `friday/analysis`; hand-merge `parts/sourcing_routes.py` and its tests (retaining both `par-22`'s `parts/global_stock.csv` third stock source and today's 4-board order packs); keep a single `U30` row in `parts/inventory.csv`.
- [x] Regenerate `parts/out/routes.csv`, `parts/out/purchase_list.csv`, and decks 13 & 14; run all parts checks.
- [x] User reviews and accepts **`par-20`** (ADC back to LTC2292), **`par-21`** (sourcing report), and **`par-22`** (merged 2-RX parts decks).
- [x] Mark goals `parts` and `rf-review` closed (`done`); mark pre-reset goal `analysis` and unrun directives `ana-06`–`ana-09`, `ana-11`, `par-19` `Status: blocked: superseded ...` (completed directives stay `done` in `docs/directives/` as the historical record; `layout-review` / `lay-01`–`lay-03` folded into `brd-07`).
- [x] Land the merged stack into `falcon_development` via one PR; create safety tag **`pre-reset-2026-12-14`**.
- [x] Drop `stash@{1}` (keep `stash@{0}` / `wip/31-data-fixes-unverified` as reference until `power/` is ported, then drop).
- [x] Move the 2026-12-13 `PLAN.md` to `docs/history/PLAN-2026-12-13.md`, install this file as `PLAN.md`, and set `board_quantity: 4` in `docs/requirements.md` and the target set.

*Purchases open (user):* 15× `CONSMA003.062` SMAs from DigiKey; `LT6232CGN#PBF` JLC pre-order awaiting quote; JLC global-sourcing order `COB202612150136857` ETA 2027-01-07.

### Step 1: Clean-Up & New Layout (branch `reset`, strict dependency order)

- [x] **Local disk bulk & `.gitignore`:**
  - Move `reports/temp/` whole to `reports/archive/temp/` (preserving any `*_your_edits_*.pptx` safely out of `git status`); copy the cited audit records (`audit_2026-12-12/`, `format_trial/PROGRESS.md`, `format_trial/AGY_AUDIT.md`) into `docs/history/`.
  - Delete `datasheets/files/PinHeader_2x8_P2.5mm/` (3.2 GB scratch dump; real 206 MB datasheets untouched), `analysis/*/build/` (1.8 GB), `analysis/17_rf_chain/` (empty ghost), `reports/cards/stageD_*`, `reports/cards/{31_power,33_rf_chain}` (keeping `reports/cards/32_sequencing/` as style reference), superseded top-level built reports (`13,14,15,16,17,20,22`), `runs/fnd-01/fw/` (1.7 GB), and `runs/fnd-06/scratch/` (51 MB); move pre-reset built reports (`18,19,30,31,32,33,34,35`) into `reports/archive/`. **Keep the remaining ~88 MB of `runs/`** (31 directive `notes.md` files + openEMS caches).
  - Add `reports/temp/`, `reports/archive/temp/`, `reports/archive/mockups/`, `reports/parts/`, `parts/reports/*/build/`, `.claude/scheduled_tasks.lock` to `.gitignore`.
  - Track leftover Friday result stamps (`results/par-11.json`, `results/par-14.json`) so `git status` is clean.
- [x] **Deck template:** Move `reports/templates/CPSL@Duke_Template.pptx` → `tools/templates/CPSL@Duke_Template.pptx` and track in git; update `tools/deck_template.py` and `tools/cardkit/`.
- [x] **Untangle shared helpers:**
  - Extract `_parse` from `tests/test_rx1_netlist.py` → `tests/helpers/netlist_parse.py` (update `tests/test_par17_changes.py`).
  - Move KiCad drawing helpers (`sch_geom.py`, `board_geom.py`, `board_locator`) from `analysis/13_parts_final/` → `tools/` (update `tools/pictures.py` and deck 14).
  - Move `build_deck_pdf` from `tools/build_report.py` → `tools/deck_template.py` so `tools/cardkit/` has zero dependency on `build_report.py`.
- [x] **Pillar 2 parts decks (`parts/reports/`):**
  - Snapshot the static build CSVs/PNGs deck 13 reads from `01_parts`, `02_pa`, `12_rail_loads`, `11_board_1rx` (8 files), and `15_rx1_powerup` (6 files, 1-RX Appendix A2) into tracked `parts/reports/decisions/data/` and repoint `decisions.yaml`.
  - `git mv` `analysis/13_parts_final` → `parts/reports/decisions/` and `analysis/14_parts_availability` → `parts/reports/availability/`; repoint `parts/final_parts.py` defaults and scope `tools/build_report.py` to output `reports/parts/{decisions,availability}.{pdf,pptx}`. Verify parts tests, `test_deck_standard.py`, and `test_build_report.py` pass.
  - Tidy stale files in `parts/`: consolidate historical/superseded records (`decisions.csv`, `check_decisions.py`, `choices.json`, `rx1_changes.csv`, `adc2rx_changes.csv`, `par03_changes.csv`, `par17_changes.csv`, `manufacturing_check.md`) into `parts/legacy/` and remove `parts/out/1rx/` and superseded same-day order packs `parts/out/orders/2026-12-14{,-2}/`.
- [x] **`spec/` & `analysis/_shared/`:**
  - Move `analysis/targets/{default,limits}.yaml` → `spec/{targets,limits}.yaml` (`board_quantity: 4`), `30_requirements/findings_register.yaml` → `spec/findings.yaml`, `30_requirements/regulatory.md` → `spec/regulatory.md`, tracked `.coe` files (`fir20.coe`, `fir_hpf_400khz_gain16.coe`) + `cb7f097` metadata → `spec/firmware/`, and `30_requirements/render_findings.py` → `tools/render_findings.py`.
  - Promote `31_power/netlist.py` → `analysis/_shared/netlist.py`; create `analysis/_shared/handover/` placeholder scaffold; repoint `tools/coverage.py`, `tools/cardkit/schema.py`, `tools/targets.py`, `tools/limits.py`, `tools/new_analysis.py`.
- [x] **Archive old tree & retired tests:**
  - `git mv` old `analysis/{00..35}` + `analysis/RUNBOOK_TEMPLATE.md` → `archive/analysis/` and all **54** retired/1-RX/old-analysis test files (keeping `test_build_report.py`, `test_deck_standard.py`, `test_build_check.py`, parts, tools & cardkit tests) → `archive/tests/`; create the 11 empty semantic domain folders under `analysis/`.
  - Configure `pyproject.toml` (`testpaths = ["tests", "analysis"]`, `addopts = "-m 'not sim'"`, excluding `archive/` and `build/`); move superseded audits, old review checklist, AD9238 fallback firmware doc, and agent trial brief (`analysis-audit-2026-12-{08,12}.md`, `analysis-review-checklist.md`, `firmware-adc-change.md`, `agent-trial-brief.md`) into `docs/history/` (keeping `docs/design-review-decks.md` live for parts decks).
- [x] **Guards & Pillar 1 polish:**
  - Add `tests/test_architecture.py` (enforcing Rules 1, 7 [no `archive/` refs], 10 [one report flow per pillar], and 11 [`@pytest.mark.sim` on simulator-calling tests]), a session-scoped `pytest` guard verifying no test mutates tracked files (Rule 11), and `tests/test_docs_paths.py` (Rule 12); add `@pytest.mark.sim` to `tests/test_sim_smoke.py`; fix `tests/test_build_check.py` so no test writes tracked files.
  - Apply the 4 open cardkit layout fixes (bars log axis, formula panel scale, zero-line label, table `visual2` in PPTX) and rebuild `fmcw3-tools` Docker image (`docker build -t fmcw3-tools docker/`) so `xelatex` runs inside Docker as well as natively.

### Step 2: Prototype Vertical Slice (branch `reset`, 2 user gates)

Subject: **rail voltage at every supply pin** in `analysis/power/` — small, consumed by most other domains, and requires a placeholder thermal hand-over itself (divider temperature).

- [x] Populate `analysis/_shared/` for this slice (`board.py`, regulator constants under `parts/`, simulator-agnostic cache + regime-specific SPICE/RF building blocks under `sim/{cache.py,spice/,rf/}`, `corners.yaml`), seed placeholder `analysis/_shared/handover/thermal.yaml`, and implement `tools/analyze.py` + `tools/handover.py` enforcing Rules 2–6, 8 (structural `deep/` & `raised_by:` checks), and 9 (`survey.json` margin/flagging + `spec/findings.yaml` ID validation, `--no-placeholders`, DAG cycle check, `<= 60 s` budget, and git-clean `--check`).
- [x] **Gate A — Breadth:** Modular layout (`models/`, `views.py`, `diagrams.py`, thin `survey.py`), `coverage.yaml` (one row per `(rail, part)` pin with limit, datasheet/page, typ/worst, corner, validity range, status), fast breadth block SPICE power-tree simulation using `analysis/_shared/sim/spice/`, publish `handover/power.yaml`, upgrade `tools/cardkit/` (styled XeLaTeX PDF, Decisions/Gaps filtering across HTML/PPTX/PDF, rendered LaTeX equations in HTML/PPTX/PDF, `next_step:` recommendations), and render breadth cards with KiCad schematic crops + netlist connection diagrams + SPICE circuit visual. **User reviews and accepts breadth layout & density.**
- [x] **Gate B — Depth:** Add one deep dive (`analysis/power/deep/headroom/` on flagged row `P10`) with a real cached SPICE circuit (`.cir`/`.asc` simulated via `./run --sim-batch`, hash-verified by `cardkit`) rendering a full `32_sequencing`-grade evidence card (KiCad + SPICE circuit, simulated waveforms/options, independent hand-calc test). **User reviews and accepts depth layout.**
- [x] Run an independent read-only check against Appendix B, write finalized **`docs/analysis-rubric.md`**, and measure both `./run tools/analyze.py power` runtime (target `< 60 s`) and the cost of a one-line fix. *(Measured 2026-12-15: full build + HTML/PPTX/PDF `~27 s`, `--check` `~7 s`, `--set` what-if `1.9 s`; pure physics models `44–236` lines each.)*

*Explicitly out of scope for Step 2:* the rest of `power/`, `thermal/`, and every other domain.

### Step 3: Audit-Prevention Hardening, Settle Rules & Live Docs; Merge `reset`

- [ ] **Automated defect-prevention guards (from Step 2 audit lessons):**
  - **Default transient settling & `uic` guard (`analysis/_shared/sim/spice/runner.py`):** Make `run_ngspice_tran(...)` enforce steady-state settling (`drift_ratio < 0.02`) and reject `uic` by default unless `startup_transient=True` is explicitly set.
  - **SPICE-vs-KiCad topology & MPN check (`analysis/_shared/netlist.py`):** Add a netlist connectivity & MPN/footprint verification helper so every committed `.cir`/`.asc` test asserts exact pin-net topology and fitted MPN/package suffix (e.g. `LMR51420YFDDCR` 1.1 MHz, `LD39200` DFN8 `40 °C/W`, `C96` across `R43`) directly against live `kicad/`.
  - **Cardkit anti-drift checks (`tools/cardkit/schema.py`):** Warn/error if a card spans multiple distinct finding IDs without `row_next_steps:`, or if a `kind: deep_dive` card's finding ID is missing from `proposed_changes:`.
  - **Datasheet source-fidelity check:** Add an automated check (under `tools/` or `tests/`) verifying that numeric constants in `analysis/_shared/parts/` appear verbatim (or via stated unit conversion) on their cited local PDF pages in `datasheets/files/`.
  - **CLI smoke & repo-guard checks (`tools/analyze.py`):** Exercise `--show` during `--check`, require a `--set` smoke test in each domain's `tests/`, and run repo-wide guard tests (`tests/test_architecture.py`, `tests/test_docs_paths.py`, `tests/test_manual.py`) as part of the mandatory directive gate.
  - **Step 5 backlog metadata (`spec/findings.yaml`):** Extend the schema & `tests/test_findings.py` with optional ranking fields (`reversible_after_order`, `blocked_by`, `fix_cost`) so `brd-01`..`brd-10` populate them incrementally.
- [ ] **Two-part `verifier` protocol & seeded-defect calibration:** Lock a two-part independent `verifier` workflow in `.claude/friday.json` and `docs/analysis-rubric.md` — (1) rubric checklist pass, plus (2) adversarial physics spot-check of the 3–5 highest-risk rows/circuits directly against `kicad/` netlist, raw PDF datasheet pages, and characteristic time/frequency scales before trusting prose. Calibrate once on a temporary scratch copy of `analysis/power/` with 2–3 planted defects (e.g. dropped bead, abs-max swapped for rec-max, unsettled transient) to confirm detection without hints.
- [ ] **Settle live docs & rules:** Update `CLAUDE.md`, `MANUAL.md`, `.claude/friday.json` (remove legacy `analysis/NN_name/writeup.md` rule; require `pytest` + `./run tools/analyze.py --check --strict-numbers` + per-directive `verifier` audit as mandatory gates for Step 4–5 directives), `analysis/README.md`, `STATUS.md`, and this `PLAN.md` to match what the prototype locked.
- [ ] Run full live-doc path check (`tests/test_docs_paths.py`), full `pytest` suite, and read-through; merge `reset` into `falcon_development`.

### Step 4: Breadth Goal (Friday goal `analysis-breadth`)

One self-contained Friday directive per domain, one mid-tier agent each, **each gated by its own independent read-only `verifier` audit against `docs/analysis-rubric.md` before being marked `done`** (plus `--breadth-only` enforcement). `brd-01` (`power`) and `brd-02` (`thermal`) run and pass audit first so downstream domains inherit verified hand-overs; `brd-03` through `brd-10` then run **in parallel**.

| Directive | Domain | Subject | Port Source (`archive/`) | Notes |
|---|---|---|---|---|
| `brd-01` | `power` | 12 V input, bucks, LDOs, rails, loads, passives | old `31_power` | Extends prototype; publishes 8 power hand-overs; **audited before `brd-03..10`** |
| `brd-02` | `thermal` | Board heat, junction temps, full BOM rated-temp audit | old `31_power` | Runs once with FPGA 100 °C bound check; publishes `thermal.yaml`; **audited before `brd-03..10`** |
| `brd-03` | `sequencing` | Power-up, power-down, 12 V removal, supervisors, cross-rail pins | old `32_sequencing` | Strips 1-RX files; consumes `power`, `thermal`, `supply_noise` hand-overs |
| `brd-04` | `rf_chain` | VCO→PA→TX, LO→mixer, RX1/RX2 LNA/balun/mixer & bias | old `33_rf_chain` | Publishes TX, front-end, leakage & mixer-IF hand-overs |
| `brd-05` | `if_adc` | Mixer→IF amp→LTC2292 ADC→decimator response, noise, overload | old `34_if_adc` | Publishes IF gain & mixer-chain NF hand-overs |
| `brd-06` | `supply_noise` | Buck & PA-keying ripple/noise at every sensitive supply pin | old `35_supply_noise` | Consumes hand-overs only (no re-running 31/34); publishes 10 V ripple |
| `brd-07` | `layout` | 2-RX RF trace impedance, ERC/DRC triage, datasheet layout screen | old `18_impedance`, `lay-01..03` | Publishes RF line/via loss, Z0, ε_eff & 12 V trace L |
| `brd-08` | `clocks` | 40 MHz TCXO, U6 buffer, ADF4158 PLL loop (20 vs 40 MHz PFD), phase noise, chirp | — (`ana-06` notes) | **New** |
| `brd-09` | `digital_io` | FPGA banks/VCCO, config/JTAG, USB FT2232H 20–32 MB/s, SD, SPI/enables | — (`ana-07` scope) | **New** |
| `brd-10` | `spurs` | All clocks/bucks/USB/PFD harmonics vs IF & RF bands, TX 2nd harmonic (11.6 GHz) | — (`ana-08` scope) | **New** |
| `brd-11` | `system` | Convergence pass replacing all placeholders (`./run tools/analyze.py --check --no-placeholders`); REQ-01..11 compliance table; refreshed `docs/board-parameters.md`; **cross-domain consistency audit across all 10 domains**; ranked Depth Backlog (using `spec/findings.yaml` ranking metadata); live-doc read-through | old `30_requirements` | **`Accept: user`** |

- [ ] **Post-`brd-11` close-out:** Delete `archive/` and retire legacy report/scaffold tools (`tools/deckkit.py`, `tools/where.py`, `tools/build_all.py`, `tools/analysis_index.py`, `tools/new_analysis.py`, `tools/cardkit/examples/`).

### Step 5: Depth Goal (Friday goal `analysis-depth`)

- [ ] User selects high-priority flagged items from `brd-11`'s ranked Depth Backlog.
- [ ] Plan directives (`dep-01`..`dep-N`) — each builds new deep-dive models on top of its breadth domain under `analysis/<domain>/deep/<topic>/`, adds `kind: deep_dive` cards with evaluated fix options (none applied), verifies against an independent physics calculation and external anchor, and passes its own per-directive two-part `verifier` audit.
- [ ] Final directive (`Accept: user`): Design Review, updated `docs/firmware-requirements.md`, and prioritized **Schematic Change List #1**.

### Step 6: Changes → Re-Check → Build

- [ ] **`changes` goal (iterative, `Accept: user` per pass):** Apply accepted schematic changes to `kicad/` → run `./run tools/analyze.py --stale` then `--all` to verify findings close and no regressions appear.
- [ ] **`build` goal (2-RX only, rewritten after Change Pass 1):** Board outline resize (+10–20 mm as needed on non-SMA edges), interactive Update PCB & single layout pass (`par-18`), post-layout `layout` + ERC/DRC + full `analyze.py --all` rerun, ordering BOMs (`par-05`), and 2-RX fab package at a new path (never `production/`).

---

## 6. Locked Reset Decisions (2026-12-14)

- Ten standalone semantic domains (`power`, `thermal`, `sequencing`, `rf_chain`, `if_adc`, `supply_noise`, `layout`, `clocks`, `digital_io`, `spurs`) plus `system`; no `NN_` prefixes; thermal separate from power.
- Old tree and 54 retired/1-RX/old-analysis test files move to `archive/` during porting and are deleted once `brd-11` is accepted (`pre-reset-2026-12-14` tag preserved). Survey models are ported and re-checked; deep dives are new work built on the breadth models.
- Prototype is the rail-voltage slice in `analysis/power/` with Gate A (breadth) and Gate B (P10 headroom deep dive).
- Power↔thermal loop is opened by evaluating FPGA static current at 100 °C rated junction with a check in `thermal/`.
- Co-located domain tests (`analysis/<domain>/tests/`); top-level `spec/`; per-owner `analysis/_shared/handover/<owner>.yaml`.
- **Two-layer simulation architecture:** `analysis/_shared/sim/` holds only shared, engine-organized building blocks (`cache.py` for SPICE/RF/EM hashing, `spice/` with regime-specific libraries `regulators_dc.lib` / future `regulators_seq.lib` / `regulators_ac.lib` + runner + vendor model index, and `rf/` for future Touchstone & openEMS stackup helpers). Each domain owns focused block testbenches under `sim/` or `deep/<topic>/` (never one monolithic full-board SPICE deck) and lists only the exact shared sim files it consumes in `freshness.yaml` to avoid cross-domain staleness cascades.
- Parts decks 13 and 14 move to `parts/reports/{decisions,availability}/`, keep `tools/build_report.py` and `docs/design-review-decks.md`, and deck 13 snapshots its static inputs (including the 1-RX appendix). `19_schematic_changes` is archived (`docs/board-changes.md` is the record).
- Deck template tracked at `tools/templates/CPSL@Duke_Template.pptx`; `reports/temp/` moved to `reports/archive/temp/`; `runs/` kept except `runs/fnd-01/fw/` and `runs/fnd-06/scratch/`; **4 boards**.
- **Per-directive two-part audit:** Every Step 4 (`brd-01`..`brd-10`) and Step 5 (`dep-01`..`dep-N`) directive passes its own independent read-only `verifier` audit (rubric checklist + adversarial physics spot-check against live `kicad/` netlist, raw PDF pages, and characteristic time/frequency scales) before being marked `done`; `brd-01` and `brd-02` pass audit before `brd-03`..`brd-10` fan out, and `brd-11` performs the cross-domain consistency audit.
- Merged parts/rf-review/analysis stack lands in `falcon_development` via one PR; Steps 1–3 run on branch `reset`.

---

## 7. Open Engineering Decisions (Yours)

- [ ] **Housing & airflow:** sets every part's local temperature and cooling feasibility.
- [ ] **TX power:** 23.6 dBm typical vs. 24.4 dBm required (finding R16) — accept or adjust pad/gain?
- [ ] **PLL PFD frequency:** 20 MHz "for now" while upstream firmware programs 40 MHz (above ADF4158's 32 MHz limit).
- [ ] **Placeholders in the link budget:** TX-to-RX isolation (40 dB), antenna gain & VSWR, target RCS/range, chirp duration, spur limit, channel phase-match requirement.
- [ ] **Regulatory position:** 5.60–5.90 GHz at 24.4 dBm extends outside the 5.725–5.875 GHz ISM band (`spec/regulatory.md`).
- [ ] **Physical & order choices:** antennas, test points & RF u.FL taps, TX 11.6 GHz harmonic filter footprint, controlled-impedance stackup, GPLv3 licence comfort.

---

## 8. Keeping Docs Current

| Document | Owns | Updated When |
|---|---|---|
| `PLAN.md` | Scope, architecture, rules, order of work, gates | Any step, gate, rule, or board strategy changes |
| `STATUS.md` | Current state, waiting on user, next actions | Every gate, order, or accepted directive |
| `CLAUDE.md`, `.claude/friday.json` | Agent rules & command conventions | Same commit that changes a rule or path |
| `MANUAL.md` | Every tool, script & `./run` mode | Same commit that adds, changes, or retires a tool |
| `analysis/README.md`, `analysis/INDEX.md` | Analysis layout, rules, live domain status | Step 1, then generated by `tools/analyze.py` |
| `analysis/<domain>/README.md` | Per-domain runbook & what-if examples | By the owning agent; verified by its check |
| `docs/analysis-rubric.md` | Breadth & depth review rubric | Step 2, and whenever an audit catches a new error class |
| `docs/history/` | Superseded plans, audits, historical notes | Append-only |

A live-doc read-through closes Steps 0, 1, 2, `brd-11`, and Step 5, backed by `tests/test_docs_paths.py`.

---

## Changing This Plan

Edit `PLAN.md` when a step, gate, rule, or board strategy changes, tick each box as it lands, and update the **As of** date. Day-to-day state belongs in `STATUS.md`.

---

## Appendix A: Hand-Over Contract (`analysis/_shared/handover/<owner>.yaml`)

| Hand-over | Owner File | Form | Consumed By |
|---|---|---|---|
| Rail voltage at each pin (typ/min/max per case, bead drop, limits) | `power.yaml` | table `(rail, part)` | `rf_chain`, `if_adc`, `supply_noise` |
| Rail set point by case | `power.yaml` | table `(rail, case)` | `sequencing`, `if_adc`, `supply_noise` |
| Rail load current | `power.yaml` | table | `sequencing`, `supply_noise` |
| Buck operating point (f_sw, min on-time, fold-back, ripple I, L, derated C) | `power.yaml` | table per buck | `if_adc`, `supply_noise` |
| 12 V input capacitance | `power.yaml` | min / typ / max | `supply_noise` |
| Regulator step response | `power.yaml` | table | `supply_noise` |
| Shared simulation building blocks (cache, SPICE regime libs, RF/EM helpers) | `_shared/sim/` (shared library, not a domain hand-over) | `cache.py`, `spice/{runner.py,regulators_dc.lib,...}`, `rf/` | `power`, `sequencing`, `supply_noise`, `if_adc`, `rf_chain`, `spurs`, `layout` |
| Dissipation per part | `power.yaml` | table per case | `thermal` |
| Local temperature per part; FPGA junction temperature | `thermal.yaml` | table | `power`, `sequencing`, `rf_chain`, `if_adc` |
| Front end: gain & NF per channel/case; mixer core | `rf_chain.yaml` | table | `if_adc`, `supply_noise`, `system` |
| TX power at connector | `rf_chain.yaml` | typ / high / low | `system`, `if_adc`, `supply_noise` |
| TX→RX leakage (delay, beat, slope, isolation) | `rf_chain.yaml` | table | `if_adc`, `supply_noise` |
| Mixer IF source impedance & level | `rf_chain.yaml` | scalars | `if_adc` |
| IF gain vs. frequency | `if_adc.yaml` | table | `supply_noise` |
| Mixer-chain noise figure | `if_adc.yaml` | table per case | `supply_noise` |
| Ripple on 10 V tune rail | `supply_noise.yaml` | typ / bound | `sequencing` |
| Line loss, Z0, ε_eff per RF segment; via loss; 12 V trace inductance | `layout.yaml` | table | `rf_chain`, `supply_noise` |

*Known open couplings stated (not closed) at breadth:* PA operating point from `rf_chain` is not fed back into `thermal`; U45 self-dissipation is not folded into its local temperature.

---

## Appendix B: Review Rubric Seed (`docs/analysis-rubric.md`)

Error classes actually caught in `docs/analysis-audit-2026-12-08.md`, `docs/analysis-audit-2026-12-12.md`, and `format_trial/PROGRESS.md`:

| Category | Defects Checked For |
|---|---|
| **Corners** | Worst corner assumed instead of searched · search on intermediate quantity · part evaluated electrically above rated temperature · defined tolerance omitted · placeholder carrying spread absent from corner table · "worst" better than typical |
| **Limits** | Wrong rail/net behind a limit · wrong limit type (abs max vs. recommended vs. typical-only) · datasheet curve applied at wrong operating condition · "Meets" claimed while governing condition is unresolved |
| **Models** | Clamp or validity edge shown as result (must say *"at least X"*) · code artefact · truncated or unsettled transient taken as steady value · small-signal model used past linear range · most favourable source taken as typical · missing or mismatched outside anchor · missing data silently treated as zero · subset of a node reported as the full node |
| **Coverage & Data** | Simulated circuit never judged · subject hand-listed instead of selected from netlist · data leaked from another board or case set · two different numbers for one quantity · upstream change shifting downstream headlines silently · stale build accepted |
| **Tests** | "By-hand" test calling the model's own function · test pinning a conclusion instead of checking physics · test mutating tracked files |
| **Presentation** | Corner label or prose contradicting data · unit/format slip (e.g. `×100` percent) · reference or wait labelled `Gap` · evidence dropped during format change · inaccurate log statement |
