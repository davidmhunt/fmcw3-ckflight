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
| **Order gate** | Breadth and depth analyses accepted → zero un-dispositioned non-closed findings (every finding with `status != "closed"` not resolved by Schematic Change List #1 explicitly marked `accept_risk`, `verify_on_bringup`, or `deferred_post_rev1`) → `docs/bringup-procedure.md` (staged first-power-up + `verify_on_bringup` checklist) & Schematic Change List #1 approved → schematic change pass applied → full analysis suite re-run green → outline resize & single 2-RX layout pass → post-layout layout/test-point/ERC/DRC checks → 2-RX fab package (new path, never `production/`) + all sourced parts in hand (external schedule anchor: JLC global-sourcing ETA **2027-01-07**). |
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
│   ├── board_parameters.yaml       #   Board link-budget parameters (created at brd-11)
│   ├── chirp.yaml                  #   As-built & planning chirp definitions (created at brd-08)
│   ├── regulatory.md               #   Cited ISM/band regulatory texts (from old 30_requirements)
│   └── firmware/                   #   Tracked extracts from fw cb7f097 (fir20.coe, fir_hpf_400khz_gain16.coe, firmware_chirp_registers.csv; XCI/XDC notes in docs/firmware-asbuilt.md)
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
│   │   ├── rf_nets.yaml            #     2-RX RF net & stage list (created at brd-04)
│   │   ├── corners.yaml            #     Shared varied parameters, ranges, sources & placeholders
│   │   └── handover/<owner>.yaml   #     Published cross-domain contracts (one file per owning domain)
│   ├── power/  thermal/  sequencing/  rf_chain/  if_adc/  supply_noise/
│   ├── clocks/  digital_io/  spurs/  layout/  bringup/
│   └── system/                     #   Requirement compliance, board parameters, ranked depth backlog
├── docs/                           # Requirements, findings.md, board-changes, rubric, goals/, directives/, history/
├── reports/                        # Gitignored outputs: reports/cards/<domain>/, reports/parts/{decisions,availability}.*
├── tests/                          # Tools, parts, KiCad, architecture & doc-path tests
└── archive/                        # Temporary porting reference (old 00–35 & 54 retired tests) — deleted at end of Step 4
```

### Uniform Per-Domain Layout (`analysis/<domain>/`)

```text
README.md           question, scope, hand-overs consumed/published, check & GUI commands, what-if examples
coverage.yaml       netlist-driven 100 % subject coverage (every part, rail, net & interface accounted for); each row names
                    the planned evaluation it answers (`answers:`, ids of spec/evaluations.yaml)
audit.yaml          the independent audit's record: which evaluations it checked, how, and the result
survey.py           thin breadth assembler: loads inputs, calls models/, builds views, writes sim/survey.json + handover/<domain>.yaml
models/             pure, independently testable physics modules (one per sub-topic; function(netlist, corners, ...) -> data)
views.py            presentation tables & summaries for cards.yaml (strictly separated from physics)
diagrams.py         KiCad schematic crops (tools/pictures.py) + netlist-derived connection diagrams -> build/fig/
run.py              thin domain CLI (--check, --survey, --deep, --set NAME=VAL, --show)
sim/                committed breadth block testbenches (.cir, .asc, EM scripts) and results (survey.json, deep/*.json)
deep/<topic>/       populated ONLY during Step 5 Depth (plus Step 2's power/deep/headroom/): physics + specialized sims (.cir/.asc/EM)
cards.yaml          presentation manifest ONLY (rendered by cardkit -> HTML, PPTX+PDF, MD+styled XeLaTeX PDF, audit.json)
freshness.yaml      SHA-256 input/output manifest (+ freshness.sha256.json)
tests/              co-located physics, model-unit, coverage & card tests (never write tracked files)
build/              gitignored scratch (.raw caches, crops, generated diagrams)
```

---

## 3. Rules of the Analysis Suite

Every rule below has an explicit enforcement path: **10 of 12** are enforced automatically by `pytest` (`tests/test_architecture.py`, `tests/test_docs_paths.py`, `tests/test_manual.py`, `tests/test_findings.py`, `tests/test_handover_and_analyze.py`) and `./run uv run python tools/analyze.py --check` (with Step 3 completing the Rule 4/5/8/9 hardening additions tagged below), and the remaining **2** engineering-judgment checks are enforced by the read-only `verifier` against `docs/analysis-rubric.md`.

| # | Rule | Requirement | Enforced By |
|---|---|---|---|
| **1** | **Stand alone** | `analysis/<x>/` reads/imports only itself, `analysis/_shared/`, `spec/`, `parts/out/` outputs, and `tools/`. `tools/` never imports any `analysis/<x>/`. Cross-domain aggregation in `system` (`brd-11`) reads published `analysis/_shared/handover/*.yaml` contracts (plus `analysis/index.yaml` and `spec/`), never sibling `sim/survey.json` files directly. | **Auto** — `tests/test_architecture.py` (AST import & path-literal scan; Step 1) |
| **2** | **One hand-over file per owner** | Any result another domain (or `system`) needs is published in `analysis/_shared/handover/<owner>.yaml` with value, unit, case, validity range, and producer hash (Appendix A). Parallel agents never edit the same hand-over file; consumers read the published value and never re-run the owner's model. | **Auto** — `tools/handover.py` + `tests/test_architecture.py` (schema, `owner == stem`, `freshness.yaml` output ownership; Step 2) |
| **3** | **Placeholders + wave convergence** | A domain starts after the owners it consumes have published, so Breadth should need no placeholder hand-over. Where one is unavoidable it carries a datasheet or requirement value, never a result of an earlier analysis, tagged `placeholder: true`; every row computed from one says so. Breadth runs in topological waves and closes at `brd-11` with a wave-ordered convergence sweep (`./run uv run python tools/analyze.py --all --no-placeholders`), re-triaging and re-auditing any domain whose statuses shift when placeholders are replaced. | **Auto** — `tools/handover.py` (placeholder propagation check) + `tools/analyze.py --all --no-placeholders` & `--check --no-placeholders` (required at `brd-11`; Step 2) |
| **4** | **Stale is an error** | A changed schematic, PCB (`kicad/fmcw3.kicad_pcb` for geometry-reading domains), spec, firmware extract (`spec/firmware/`), consumed `parts/out/` CSV, or hand-over marks downstream consumers stale (`./run uv run python tools/analyze.py --stale`); `--check` fails on stale data and nothing re-runs silently. `freshness.yaml` names each `_shared/` and `spec/` input, never a wildcard, so a new shared file makes no other domain stale. | **Auto** — `tools/analyze.py --check` via `tools/freshness.py` SHA-256 hashes + `tests/test_architecture.py` input-coverage and no-wildcard guards (Step 2 / Step 3) |
| **5** | **No loop between power and thermal** | Strictly acyclic at both the quantity AND domain/file level: `power/` does **not** consume `thermal.yaml`. `power/` evaluates FPGA static current at its rated 100 °C junction (DS181 p3) and divider/passive TCR at `ambient` (`0–70 °C`) plus a fixed `rated_bound` component-rating corner, publishing `power.yaml` non-placeholder in one pass; `thermal/` runs in one pass consuming `power.dissipation` and fails its check if a predicted FPGA `Tj > 100 °C` or a BOM part past its rated temperature is not a flagged row with a finding. | **Auto** — quantity + domain-level DAG cycle check in `tools/handover.py` + `analysis/thermal/tests/` bound assertions (`Tj_max <= 100 °C`, BOM rating bounds; Step 3 / `brd-02`) |
| **6** | **One fast command** | `./run uv run python tools/analyze.py <domain>` runs survey, tests, and full card render (HTML, PPTX, XeLaTeX PDF, LibreOffice PDF) with a **1200 s** wall-clock budget that guards against hung runs, not a target to trim analyses for (a complete analysis may take 5 to 10 min or longer) (simulations cached by input hash); `--all` runs independent domains in parallel waves; `--check` validates without writing tracked files. | **Auto** — `tools/analyze.py` wall-clock budget (`<= 1200 s` default) + `git status --porcelain` cleanliness check on `--check` (Step 2 / Step 3) |
| **7** | **Port and re-check at breadth** | New domain folders start empty and stand alone. An archived model may be a starting point, re-checked against its datasheet and schematic source; no bulk copying, no stored result reused, and nothing in the new domain names an earlier analysis (2026-12-15). | **Auto + Verifier** — `tests/test_architecture.py` forbids any import/path reference to `archive/` from `analysis/` (Step 1); `verifier` checks datasheet/schematic re-verification against `docs/analysis-rubric.md` |
| **8** | **Deep dives are new work** | Every deep dive in Step 5 derives from the new breadth models rather than porting legacy deep-dive folders from `archive/`. | **Auto + Verifier** — `tools/analyze.py --check --breadth-only` (Step 4 directive gates; exempts only Step 2 prototype `power/deep/headroom/` & card `p10_headroom_deep`) + `tests/test_architecture.py` structural `raised_by:` validation (Step 2 / Step 3); `verifier` confirms new derivation vs. legacy copy |
| **9** | **Breadth flags and stops** | A breadth row is flagged when its worst-case margin is **< 3 dB** or **< 10 %**, it is out of range, it has no runnable model, or its uncertainty exceeds its margin. For `bringup`, a missing required test point or a powered state not judged by `sequencing` counts as "out of range" and is flagged like any other row. Flagged rows get a finding ID in `spec/findings.yaml` and are deferred to Depth — never chased during Breadth. Each finding carries a **severity**, judged by consequence and not by margin: **A** = damages the board, or the board will not work without rework (foreseeable handling such as a reversed supply or hot-plugging included); **B** = marginal or outside a datasheet limit; **C** = robustness, performance or bring-up convenience. An A carries a one-line `severity_reason` naming what breaks. Rating is a classification, not an investigation. Every non-closed finding (`status != "closed"`) not fixed by Change List #1 must receive an explicit disposition before the Order Gate. | **Auto** — `tools/analyze.py --check` validates `sim/survey.json` flagging & finding IDs + `tools/render_findings.py` & `tests/test_findings.py` validate `spec/findings.yaml` schema, `severity` (an A needs its `severity_reason`), preserved seeded IDs, per-domain prefixes of new IDs, `docs/findings.md` sync, and Step 5 disposition gate (Step 2 / Step 3); `verifier` checks each severity against its consequence |
| **10** | **One report flow per pillar** | All engineering analyses render exclusively through `tools/cardkit/` (`cards.yaml`) with zero hand-typed stale numbers. The two operational parts decks keep `tools/build_report.py` and `docs/design-review-decks.md`. | **Auto** — `tests/test_architecture.py` enforces `cards.yaml` only in `analysis/<domain>/` (forbidding `writeup.md`, `deck.yaml`, `deck_gen.py`, `build_report`/`deckkit`/`deck_template`) and forbids `cardkit` imports in `parts/reports/` + `tools/analyze.py --check --strict-numbers` (Step 1 / Step 2) |
| **11** | **Tests never write tracked files** | No test mutates tracked files; simulator smoke tests carry `@pytest.mark.sim` and stay out of the fast default `pytest` run. | **Auto** — session-scoped `pytest` guard checking `git diff --name-only` before/after + `pyproject.toml` `addopts = "-m 'not sim'"` + `tests/test_architecture.py` checking simulator-calling tests carry `@pytest.mark.sim` (Step 1) |
| **12** | **Docs move with the change** | Any commit that moves, renames, adds, or retires a file or CLI tool updates live docs (`MANUAL.md`, `PLAN.md`, `STATUS.md`, `docs/analysis-rubric.md`, `README.md`, etc.) in the same commit. | **Auto** — `tests/test_docs_paths.py` (broken links in live docs) + `tests/test_manual.py` (every CLI tool registered in `MANUAL.md`; Step 1 / Step 3) |

### Breadth vs. Depth Contract

| Dimension | Breadth (Step 4) | Depth (Step 5) |
|---|---|---|
| **Coverage** | 100 % of domain's subject, selected from the live KiCad netlist | Only the flagged rows selected by the user from the Breadth backlog |
| **Method** | Datasheet arithmetic, S-parameter cascade, compact behavioural screening, and fast shared-model SPICE cross-checks (e.g. `ngspice` DC/corner tree) where applicable | Full LTspice transient/AC sweeps, openEMS 3D EM, Monte Carlo, trade studies |
| **Auditability** | Limit with datasheet + page + type; typical & worst with corner; model validity range (clamped values read *"at least X"*, never bare clamp); status | Same, plus an independent hand-calculation physics test and an external anchor (hardware, eval board, or limiting case) |
| **When something fails** | Flag (`finding: <ID>` with its `severity`, `needs_depth: true`), explain the issue + short recommended `next_step:`, and **stop** | Add `deep/<topic>/` + `kind: deep_dive` card (`raised_by:`) + specialized simulation & evaluated fix options (none applied) |
| **Output** | Compact breadth deck, HTML & styled PDF: scope, Decisions/Gaps summary (severity A first), KiCad/netlist diagrams, LaTeX equations, survey tables, next steps | Full `32_sequencing`-grade evidence deck, HTML & styled PDF (KiCad/SPICE/EM circuits, waveforms, options, decisions) |

**Mandatory-Depth / Bench-Required Topics (never closed via Breadth `no_follow:`):** Un-screenable dynamic/EM physics — specifically **buck & LDO loop stability** (`P2`, `P18`, `P36`), **PLL loop filter stability** (`R2`, `N2`), **12 V hot-plug transient** (`P4`, `P22`), and **RF matching & TX-to-RX isolation** (`R4`, `R5`, `R7`, `R15`, `I9`) — must carry `needs_depth: true` at Breadth and either enter Step 5 Depth or receive an explicit user-approved `verify_on_bringup` disposition in `spec/findings.yaml`. (Cardkit's `no_follow:` is forbidden on these finding IDs.) A row with no runnable model is rated by the worst credible consequence of the failure it could not screen: A if that damages the board or forces rework.

---

## 4. Order of Work

Steps 0–3 run **interactively with the user** on a dedicated `reset` branch so layout, cleanup, and prototype style converge quickly. The **Friday harness** takes over at Step 4 (`analysis-breadth`) and Step 5 (`analysis-depth`).

| Step | Milestone | Mode / Branch | Gate ("Done When") |
|---|---|---|---|
| **0** | Join parts fork, close `parts` & `rf-review`, land clean base | Interactive (`friday/analysis` → `falcon_development`) | `par-20`, `par-21`, `par-22` accepted; single PR merged into `falcon_development`; tag `pre-reset-2026-12-14`; `PLAN.md` replaced; `board_quantity: 4` |
| **1** | Repo clean-up, Pillar 2 reorg, Pillar 1 polish | Interactive (`reset`, 1 commit per move) | Target layout live with empty domain folders; `parts`, `cardkit`, architecture & doc-path tests all green; Docker `xelatex` built |
| **2** | Prototype vertical slice (`analysis/power/` rail voltage + P10) | Interactive (`reset`, **2 user gates**) | Gate A (breadth cards) & Gate B (P10 deep-dive card) accepted; `tools/analyze.py` & `docs/analysis-rubric.md` locked; `<60 s` check proven |
| **3** | Hardening, cycle removal, settle rules & live docs; merge `reset` | Interactive (`reset` → `falcon_development`) | `power`↔`thermal` cycle eliminated (Option A); Step 2 audit-prevention guards & findings-test updates landed; `verifier` calibrated on undisclosed defects; `CLAUDE.md`, `MANUAL.md`, `.claude/friday.json`, `analysis/README.md`, `STATUS.md`, `PLAN.md` match prototype; `reset` merged |
| **4** | **Breadth** (Friday goal `analysis-breadth`) | Friday (11 standalone domains in topological waves + `system`) | Housing & airflow confirmed/baselined before `brd-02`; every domain audited per-directive against `docs/analysis-rubric.md` (with 2nd verifier calibration on `rf_chain`); `brd-12` generates `docs/bringup-procedure.md`; wave-ordered convergence pass `--no-placeholders` green; cross-domain consistency & ranked Depth Backlog accepted; `archive/` deleted |
| **5** | **Depth** (Friday goal `analysis-depth`) | Friday (scoped to user-selected backlog) | Targeted evidence decks, `docs/firmware-requirements.md`, updated `docs/bringup-procedure.md` (with `verify_on_bringup` checklist), zero un-dispositioned non-closed findings, and Schematic Change List #1 accepted |
| **6** | **Changes → Re-check → Build** | Friday + KiCad GUI (anchor: JLC ETA `2027-01-07`) | Approved schematic edits applied (`changes`) → `analyze.py --all` green → single outline resize & layout pass, post-layout checks, ordering BOMs, 2-RX fab package (`build`) |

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
- [x] Drop `stash@{1}`; `stash@{0}` / `wip/31-data-fixes-unverified` were dropped on 2026-12-15 (the user: not needed), with the pre-reset branches and the old clones.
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
- [x] Run an independent read-only check against Appendix B, write finalized **`docs/analysis-rubric.md`**, and measure both `./run tools/analyze.py power` runtime and the cost of a one-line fix. *(Measured post-Step-3 hardening 2026-12-15: full build + HTML/PPTX/XeLaTeX+LibreOffice PDF `~80 s`, `--no-pdf` `~25 s`, `--check` incl. PDF table-text & `--show` guards `~21 s`, `--set` what-if `~2 s`; default Rule 6 budget raised to `180 s` in Step 3; pure physics models `44–236` lines each.)*

*Explicitly out of scope for Step 2:* the rest of `power/`, `thermal/`, and every other domain.

### Step 3: Cycle Removal, Audit-Prevention Hardening, Settle Rules & Live Docs; Merge `reset`

- [x] **Break the `power` ↔ `thermal` staleness cycle (Option A — fix first):**
  - Remove `analysis/_shared/handover/thermal.yaml` as an input to `analysis/power/` across all Step 2 files (`survey.py`, `models/`, `views.py`, `diagrams.py`, `deep/headroom/headroom_deep.py`, `freshness.yaml`, `cards.yaml`, `README.md`, `tests/test_power_voltage.py`, and `power.yaml` `consumes:`) and delete the stale placeholder `analysis/_shared/handover/thermal.yaml` seed until `brd-02` publishes (so `--check --no-placeholders power` passes cleanly). Evaluate divider/passive TCR in `power/` over `ambient` (`0–70 °C`) plus a fixed `rated_bound` component-rating corner (updating `analysis/_shared/corners.yaml`) so `power.yaml` publishes cleanly non-placeholder in one pass; `thermal/` (`brd-02`) asserts FPGA `Tj <= 100 °C` and every BOM part's `T_local` against its rating.
  - Remove the mutual-cycle special case in `tools/analyze.py` (`_execution_waves`), register `bringup` in `DOMAINS` (creating the empty `analysis/bringup/` folder in Step 3), extend `HANDOVER_OWNERS` (and `analysis/_shared/handover/README.md`) to cover all 10 publishing physics domains (Appendix A; `bringup` publishes no hand-over file), tighten `tools/handover.py` to reject domain-level hand-over cycles as well as quantity-level cycles, and update `tests/test_handover_and_analyze.py` (`test_rule5_*`) to assert that domain-level `power`↔`thermal` cycles are rejected.
  - Lock the declared Breadth thermal convection baseline (`h_still_w_m2k: 10.0` primary + `h_vented_w_m2k: 20.0` sensitivity) in `analysis/_shared/corners.yaml` so `brd-02` cannot stall downstream waves if final enclosure selection is still pending (user reviews Housing & airflow explicitly before `brd-02`).
- [x] **Automated defect-prevention guards (from Step 2 audit lessons):**
  - **Mode-separated, period- & time-scale-aware transient settling + `uic` guard (`analysis/_shared/sim/spice/runner.py`):** Reject `uic` by default unless `startup_transient=True`. Separate DC operating-point settling (`mode="dc"`: `|mean_2 - mean_1| <= max(1e-4 * |mean|, 1e-6)`) from AC ripple settling (`mode="ripple"`: require `period_s`, align half-windows to exact integer cycles, and assert both DC drift `|mean_2 - mean_1| <= max(0.02 * pp, 1e-9)` and cycle-to-cycle amplitude stability `|pp_2 - pp_1| <= max(0.02 * pp, 1e-9)` so a 5 V DC bias never swallows sub-mV ripple), plus `max_tau_s` asserting `settle_start >= 5 * max_tau_s` (and `verifier` verifies `max_tau_s` against the `.cir` RC time constants).
  - **SPICE-vs-KiCad topology & MPN check (`analysis/_shared/netlist.py`):** Add a netlist connectivity & MPN/footprint verification helper so every committed `.cir`/`.asc` test asserts exact pin-net topology and fitted MPN/package suffix directly against live `kicad/`, and wire it into `analysis/power/tests/`.
  - **Cardkit anti-drift checks (`tools/cardkit/schema.py`):** Warn/error if a card spans multiple distinct finding IDs without `row_next_steps:`, if a `kind: deep_dive` card's finding ID is missing from `proposed_changes:`, or if `no_follow:` is applied to a mandatory-depth finding ID (and add per-row `row_no_follow:` support so wide-band triage does not blanket an entire multi-row card).
  - **Curve-aware datasheet table-text check:** Add `source_kind` (`table` | `curve` | `derived`, default `table`) to `analysis_kit.Constants.const(...)` and add a lightweight PDF text extractor (`pypdf` in `pyproject.toml`, or `pdftotext`) with SI-to-datasheet unit normalization (`nA`, `µA`, `mV`, `MHz`, `kΩ`, etc.). Verify that `table`-sourced constants in `analysis/_shared/parts/` match both their normalized numeric value and an identifying parameter symbol/keyword on their cited local PDF page in `datasheets/files/`; exempt `curve`/`derived` entries for visual `verifier` inspection, and document that passing is **necessary, not sufficient** (catches transcription typos/wrong pages, while `verifier` checks row/condition/limit-type).
  - **Staleness graph, `PROTOTYPE_DEEP` scoping & stage-aware architecture guards (`tests/test_architecture.py`, `tools/analyze.py`):** Enforce that any domain importing `board` lists `kicad/fmcw3.kicad_pcb` in `freshness.yaml`, and any domain reading `parts/out/` or `spec/firmware/` lists those inputs in `freshness.yaml`. Scope `PROTOTYPE_DEEP` card exemption in `tools/analyze.py` strictly to `p10_headroom_deep` (not all `kind: deep_dive` cards on `power/`). Stop hard-coding `breadth_only=True` in global `tests/test_architecture.py` (keep `--breadth-only` enforced in Step 4 directive gates so Step 5 `deep/` directories do not break `pytest`).
  - **CLI smoke & repo-guard gate (`tools/analyze.py` & `.claude/friday.json`):** Exercise `--show` during `tools/analyze.py --check`, require a `--set` smoke test in each domain's `tests/`, and require the separate repo-guard `pytest` command (`tests/test_architecture.py`, `tests/test_handover_and_analyze.py`, `tests/test_docs_paths.py`, `tests/test_manual.py`, `tests/test_findings.py`) in `.claude/friday.json` (kept separate from `analyze.py --check` to avoid recursion). Also register `docs/analysis-rubric.md` in `tests/test_docs_paths.py`.
  - **Findings register modernization (`spec/findings.yaml`, `tools/render_findings.py`, `tests/test_findings.py`):** Extend `tools/render_findings.py` (`OPTIONAL`, `optional_problems()`) and `spec/findings.yaml` schema with optional Step 5 ranking fields (`reversible_after_order`, `blocked_by`, `fix_cost`) and Order-Gate `disposition` (`accept_risk` | `verify_on_bringup` | `deferred_post_rev1`). Update `tests/test_findings.py` to preserve all 94 seeded IDs while allowing new Step 4/5 findings, accepting `brd-*`/`dep-*` directives and `analysis-breadth`/`analysis-depth` goals in `DIRECTIVE`/`goal_of`, relaxing legacy `ana-06`–`ana-09` cross-checks as findings migrate, and removing frozen `94`/`73 open` count pins. Flag legacy `{data: analysis/NN_...}` template paths in `spec/findings.yaml` for cleanup/migration as each owning domain lands in Step 4.
- [x] **Two-part `verifier` protocol & undisclosed seeded-defect calibration:** Lock the two-part independent `verifier` workflow in `.claude/friday.json` and `docs/analysis-rubric.md` — (1) rubric checklist pass, plus (2) adversarial physics spot-check of **3–4 highest-risk/flagged rows or circuits PLUS 2–3 randomly sampled `Meets` rows (all if `< 3`)** directly against `kicad/` netlist, raw PDF datasheet pages, and characteristic time/frequency scales before trusting prose. Calibrate once in Step 3 on a temporary scratch copy of `analysis/power/` with **3–4 undisclosed defects not named in any doc**, measuring **both defect recall and false-positive rate on clean rows** (repeated once more on `rf_chain` in Step 4). *(Calibrated 2026-12-15: **4/4 defect recall (100%)**, **0/24 false positives (0%)** across 14 clean flagged + 10 clean `Meets` rows.)*
- [x] **Settle live docs & rules:** Update `CLAUDE.md`, `MANUAL.md` (fixing `analyze.py`/`handover.py` CLI flags), `README.md` (replacing legacy `analysis/00_baseline` / `build_all.py` examples), `.claude/friday.json` (remove legacy `analysis/NN_name/writeup.md` rule; require repo-guard `pytest` + `./run uv run python tools/analyze.py --check --strict-numbers` [`--breadth-only` in Step 4] + per-directive `verifier` audit as mandatory gates for Step 4–5 directives), `analysis/README.md`, `STATUS.md`, and this `PLAN.md` to match what the prototype locked.
- [x] Run full live-doc path check (`tests/test_docs_paths.py`), full `pytest` suite, `./run uv run python tools/analyze.py --check --strict-numbers --no-placeholders power`, and read-through; merge `reset` into `falcon_development`.

### Step 4: Breadth Goal (Friday goal `analysis-breadth`)

- [x] **Preparation (2026-12-15):** severity A widened and enforced, report lists A first, finding-ID prefix per domain, no wildcards over shared inputs, `tools/lane.py` for parallel lanes.

One self-contained Friday directive per domain, one mid-tier agent each, **each gated by its own two independent read-only reviews (`tools/audit.py`) against `docs/analysis-rubric.md` before being marked `done`** (plus `./run uv run python tools/analyze.py --check --breadth-only --strict-numbers <domain>`). Directives execute in **topological waves** matching Appendix A so downstream domains inherit audited real hand-overs with minimal placeholder churn. The schedule is in `docs/goals/analysis-breadth.md`; `tools/lane.py` reads its `## Waves` table. Every planned evaluation is in `spec/evaluations.yaml` (below). In outline:

- **Wave 1 (one after the other, to settle the template):** `brd-01` (`power`), then `brd-07` (`layout`, the first domain built from an empty folder)
- **Wave 2a (`brd-02`, confirm §7 Housing & airflow decision/baseline first):** `thermal`.
- **Wave 2b (`brd-14`, 2026-12-18):** no domain: the step, test, evidence and review checks (`tools/steps.py`, `tools/audit.py`, `tools/usage.py`, `spec/gates.yaml`, the cardkit report checks) that hold every later directive to the brief `docs/lane-brief.md`.
- **Wave 2b+ (`brd-15`, done 2026-12-18):** no domain: Docker images pinned (dated apt snapshots, hashed pip packages, exact sources) and checked equal to native KiCad on a second machine; the lane gate runs through `./run`, so lanes need no native KiCad. See `docker/README.md`.
- **Wave 2c (parallel lanes, under the new checks; done 2026-12-18):** `brd-08` (`clocks` — scoped to TCXO, U6 buffer, ADF4158 PLL loop & intrinsic phase-noise spectrum, publishing `clocks.yaml`; clock-supply spur folding & leakage phase-noise floor stay downstream in `supply_noise` / `system`), `brd-09` (`digital_io`)
- **Wave 3 (done 2026-12-19):** `brd-04` (`rf_chain` — creates `analysis/_shared/rf_nets.yaml` and includes the **2nd undisclosed seeded-defect `verifier` calibration** to confirm cross-domain recall & false-positive rate outside power; calibrated 2026-12-19: **4/4 recall, 0/37 false positives**)
- **Wave 4 (dependency tail; `brd-05`, `brd-06`, `brd-03` and `brd-10` done 2026-12-19, wave 4 closed — each starts when the owners it consumes have published):** `brd-05` (`if_adc`) → `brd-06` (`supply_noise` — consumes `power.yaml`, `layout.yaml`, `clocks.yaml`, `rf_chain.yaml`, `if_adc.yaml`) → `brd-03` (`sequencing`) and `brd-10` (`spurs` — consumes `power.yaml`, `clocks.yaml`, `rf_chain.yaml`, `if_adc.yaml`, `supply_noise.yaml`) in parallel lanes
- **Wave 5 (`brd-12`, done 2026-12-19):** `bringup` — runs after `brd-03`, `brd-08`, and `brd-09` pass audit and before `brd-11`; consumes `power`, `sequencing`, `clocks`, and `digital_io` hand-overs; generates `docs/bringup-procedure.md`; publishes no hand-over file.
- **Wave 6 (`brd-11`, `Accept: user`):** `system` topological wave convergence sweep (`./run uv run python tools/analyze.py --all --no-placeholders`), cross-domain audit across all 11 domains (via published `analysis/_shared/handover/*.yaml` contracts, `analysis/index.yaml`, and `spec/findings.yaml`), and ranked Depth Backlog.

As each `brd-*` domain lands, clean or migrate any legacy `{data: analysis/NN_...}` template paths belonging to its findings in `spec/findings.yaml`, and check each of those findings against severity A (`P4`, reverse polarity, and `P22`, hot-plug, are likely).

**Planned evaluations (`spec/evaluations.yaml`, `tools/evaluations.py`).** Coverage of parts and nets does not prove that a planned analysis was done, so each planned evaluation has a permanent id (`PWR-07`) in one register, with its domain, directive, screening method and findings. `coverage.yaml` rows name the evaluation they answer. `tools/evaluations.py`, run by `analyze.py --check`, fails when a planned evaluation has no result, when a lesser method was used without a stated reason, when a finding has no owner or two, or when a generated table is out of date. The table in each directive and the status page `docs/evaluations.md` are generated from the register, and status comes from the results, never typed. The check proves that an evaluation was done and linked, not that it is right: that stays with the domain's hand-calculation tests and the audit, which records what it checked in `analysis/<domain>/audit.yaml`. Adding, dropping or rewording an evaluation is the user's decision. Step 5 adds its deep dives to the same register, each with the evaluation that raised it (`raised_by`).

**Lanes (parallel drafting, `tools/lane.py`).** friday runs a goal's directives one at a time in the main checkout. In a parallel wave each domain is drafted in its own temporary worktree, `.lanes/<id>` on the local branch `lane/<id>`, and comes back to the main checkout as one commit. Every directive, in a lane or in series, has a commit for each of its steps (`tools/steps.py`, below). Verify, the independent audit, the user's review and `friday finish` all happen in the main checkout, in the goal's order.

1. `lane.py new <id>` for each directive of the wave. It refuses while an earlier wave is unfinished, a lane of another wave is open, a leftover exists, or the main checkout has uncommitted files.
2. Draft in the lane and commit each step as `<id> step N` with the `Directive: <id>` trailer (one or more commits per step; an empty commit for a step that changes no files), until the domain's own gate passes there: `lane.py check <id>` runs `analyze.py --check --breadth-only --strict-numbers`, the domain tests and `evaluations.py --check <domain>` in the lane, and lets through only a new finding of the lane's prefix that no evaluation names yet (printed as the landing to-do). **A lane changes only:** `analysis/<domain>/`, its hand-over file, *new* files under `analysis/_shared/` and `spec/`, its findings (new ones with its prefix; a seeded one only if the main checkout's `answered_by` already names the directive, so assign every open seeded finding when the goal is planned), new entries in `datasheets/manifest.yaml`, and for `brd-12` `docs/bringup-procedure.md`. Everything else (`STATUS.md`, `PLAN.md`, tools, tests, existing shared files, dependencies) changes in the main checkout, after landing. The index files and `docs/findings.md` are generated again at landing.
3. `friday start <id>`, then `lane.py land <id>`. It refuses a lane whose branch fails `tools/steps.py --check <id> --ref lane/<id>`, and writes one `Lane-step: N <sha> <subject>` line per step into the landing commit, since landing squashes the lane. A conflict stops before the main checkout is touched; `lane.py sync <id>` brings it into the lane to be resolved there. New datasheets and run notes are copied over.
4. Rebuild the domain, run Verify and the audit, fix what they find in the main checkout, `friday finish <id>`, then `lane.py clean`.

The step check is not specific to lanes: `tools/steps.py --check <id>` applies to a directive run in series too, and a guard in `tests/test_architecture.py` runs it for every directive that is started, awaiting review or blocked. It skips a directive that is `done`, and one not yet started. The brief given to the agent is `docs/lane-brief.md`.

Clean-up is part of the flow: `clean` removes a lane only when its directive is `done` and nothing in it is unsaved; `new` runs `clean` first; `drop` refuses while work is unsaved; `lane.py status --strict` fails while any lane exists and is run at the end of each wave. Lane branches are never pushed.

| Wave | Directive | Domain | Subject | Earlier work, for ideas only (`archive/`, Rule 7) | Notes |
|---|---|---|---|---|---|
| 1 | `brd-01` | `power` | 12 V input, bucks, LDOs, rails, loads, passives | old `31_power` | Extends prototype; non-placeholder (Option A); publishes all `power.yaml` hand-overs (Appendix A) |
| 1 | `brd-07` | `layout` | 2-RX RF trace impedance, ERC/DRC triage, datasheet layout screen | old `18_impedance`, `lay-01..03` | Uses §7 `JLC06161H-3313` baseline stackup (`docs/references/jlc-impedance-2026-12-15.md`); publishes `layout.yaml` (RF line/via loss, Z0, ε_eff, 12 V trace L); hashes `kicad/fmcw3.kicad_pcb` |
| 2 | `brd-02` | `thermal` | Board heat, junction temps, full BOM rated-temp audit | old `31_power` | **Address §7 Housing & airflow first** (or run declared `h=10/20` baseline); asserts FPGA `Tj <= 100 °C` & BOM ratings; publishes `thermal.yaml` |
| 2 | `brd-08` | `clocks` | 40 MHz TCXO, U6 buffer, ADF4158 PLL loop (40 MHz PFD as built, 20 MHz special case), intrinsic phase noise, chirp | — (`ana-06` notes) | **New**; check §7 PLL PFD decision; creates `spec/chirp.yaml`; hashes `spec/firmware/`; publishes `clocks.yaml` (supply-spur folding stays in `supply_noise`) |
| 2 | `brd-09` | `digital_io` | FPGA banks/VCCO, config/JTAG, USB FT2232H 20–32 MB/s, SD, SPI/enables | — (`ana-07` scope) | **New**; cross-checks `docs/firmware-asbuilt.md` pin/bank table; publishes `digital_io.yaml` summary |
| 3 | `brd-04` | `rf_chain` | VCO→PA→TX, LO→mixer, RX1/RX2 LNA/balun/mixer & bias | old `33_rf_chain` | Creates `analysis/_shared/rf_nets.yaml`; consumes real `power`, `layout`, `thermal`; publishes `rf_chain.yaml`; **2nd verifier calibration** |
| 4 | `brd-05` | `if_adc` | Mixer→IF amp→LTC2292 ADC→decimator response, noise, overload | old `34_if_adc` | Consumes real `power`, `thermal`, `clocks`, `rf_chain`; publishes `if_adc.yaml`; hashes `spec/firmware/` |
| 4 | `brd-06` | `supply_noise` | Buck & PA-keying ripple/noise at every sensitive supply pin (incl. clock & VCO/PLL tune) | old `35_supply_noise` | Consumes hand-overs only (`power`, `layout`, `clocks`, `rf_chain`, `if_adc`); publishes `supply_noise.yaml` |
| 4 | `brd-03` | `sequencing` | Power-up, power-down, 12 V removal, supervisors, cross-rail pins | old `32_sequencing` | Strips 1-RX files; consumes real `power`, `thermal`, `supply_noise`; publishes `sequencing.yaml` (incl. `safe_powered_states` for `bringup`) |
| 4 | `brd-10` | `spurs` | All clocks/bucks/USB/PFD harmonics vs IF & RF bands, TX 2nd harmonic (11.6 GHz) | — (`ana-08` scope) | **New**; beside `brd-03`, because the spur levels come from `rf_chain`, `if_adc` and `supply_noise` (also consumes `power` and `clocks`); publishes `spurs.yaml` summary |
| 5 | `brd-12` | `bringup` | Test-point coverage, rail isolation options, first-power-up procedure | — (new) | **New**; runs after `brd-03`, `brd-08`, `brd-09` pass audit and before `brd-11`; consumes `power`, `sequencing`, `clocks`, `digital_io` hand-overs; publishes nothing; generates `docs/bringup-procedure.md`; gated by the same per-directive two-review `verifier` audit |
| 6 | `brd-11` | `system` | Topological wave convergence sweep (`./run uv run python tools/analyze.py --all --no-placeholders`, re-triaging/re-auditing any status flips); firmware provenance check (`spec/firmware/README.md` & `docs/firmware-asbuilt.md` vs `fmcw3-ckflight-fw` `cb7f097`); REQ-01..11 compliance table; creates `spec/board_parameters.yaml` & refreshes `docs/board-parameters.md`; **cross-domain consistency audit across all 11 domains**; ranked Depth Backlog (by `severity`, then `fails_at` typical before worst case, then `reversible_after_order` and `fix_cost`, all in `spec/findings.yaml`), with severities reconciled so one consequence has one rating in every domain; live-doc read-through | old `30_requirements` | **`Accept: user`** |
| 6 | `brd-13` | — | Close-out: what live files still need is moved out of `archive/`, then `archive/` and the legacy report tools are deleted | — | Runs after the user accepts `brd-11`; `Accept: user` |

**`brd-12` (`bringup`) directive scope:**
- *Coverage (selected from the live netlist):* every rail has a test point with a ground pad nearby; every enable, power-good, clock, reset, and config signal is reachable. No test pads on RF traces, the VCO tune line, the PLL loop filter, or IF inputs; RF access is via u.FL taps only.
- *Isolation (evaluated options, none applied):* (a) one break per regulator output feeding the FPGA, placed after the regulator's feedback sense point, using a 0 Ω resistor or an existing bead on high-current rails rather than a solder jumper; (b) one break between the RF/PA supply and the digital side; (c) no breaks, current-limited bench supply only.
- *Sequencing safety rule:* every powered state in the procedure must be a state the `sequencing` domain has judged safe. FPGA rail breaks are closed together with power off, never one at a time.
- *Deliverable:* generated `docs/bringup-procedure.md` with stage order, expected voltage per test point, and bench-supply current limit per stage, all taken from the `power` hand-over.

- [ ] **Post-`brd-11` close-out (`brd-13`, after the user accepts `brd-11`):** Move what live files still need out of `archive/` (the two candidate filter `.coe` files cited by `docs/firmware-requirements.md`) and repair the old `analysis/NN_` references in live docs, then delete `archive/` and retire legacy report/scaffold tools (`tools/deckkit.py`, `tools/where.py`, `tools/build_all.py`, `tools/analysis_index.py`, `tools/new_analysis.py`, `tools/cardkit/examples/`, plus their unit tests and `MANUAL.md` entries in the same commit).

### Step 5: Depth Goal (Friday goal `analysis-depth`)

- [ ] User selects high-priority flagged items from `brd-11`'s Depth Backlog, ranked by severity (`bringup` findings join the ranked Depth Backlog alongside all other domains, including mandatory-depth topics unless explicitly dispositioned `verify_on_bringup`).
- [ ] Plan directives (`dep-01`..`dep-N`) — each builds new deep-dive models on top of its breadth domain under `analysis/<domain>/deep/<topic>/`, adds `kind: deep_dive` cards with evaluated fix options (none applied), verifies against an independent physics calculation and external anchor, and passes its own per-directive two-review `verifier` audit (`tools/audit.py --check`).
- [ ] **Order-Gate Finding Disposition & Bring-Up Verification Section:** Before Step 5 closes, enforce **zero un-dispositioned non-closed findings** in `spec/findings.yaml` — every finding with `status != "closed"` (covering `open`, `confirmed`, and `corrected`) not resolved by Schematic Change List #1 must carry a user-approved `disposition` (`accept_risk`, `verify_on_bringup`, or `deferred_post_rev1`) with rationale. Accepted test points and rail isolation breaks from `brd-12` go into **Schematic Change List #1**, and all `verify_on_bringup` findings are aggregated into the bench-verification checklist section of `docs/bringup-procedure.md` alongside the final Design Review.
- [ ] Final directive (`Accept: user`): Design Review, firmware provenance check + updated `docs/firmware-requirements.md`, updated `docs/bringup-procedure.md` (staged power-up + `verify_on_bringup` checklist), zero un-dispositioned non-closed findings check, and prioritized **Schematic Change List #1**.

### Step 6: Changes → Re-Check → Build

*External schedule anchor:* JLC global-sourcing order `COB202612150136857` ETA **2027-01-07** (target window for completing Change Pass 1 & `build` readiness before board order).

- [ ] **`changes` goal (iterative, `Accept: user` per pass):** Apply accepted schematic changes to `kicad/` → run `./run uv run python tools/analyze.py --stale` then `--all` to verify findings close and no regressions appear.
- [ ] **`build` goal (2-RX only, rewritten after Change Pass 1):** Board outline resize (+10–20 mm as needed on non-SMA edges), interactive Update PCB & single layout pass (`par-18`), post-layout `layout` + `thermal` (triggered via `kicad/fmcw3.kicad_pcb` freshness) + ERC/DRC + full `./run uv run python tools/analyze.py --all` rerun, post-layout check that every required test point exists and is probe-accessible, regenerate `docs/bringup-procedure.md` with final reference designators, ordering BOMs (`par-05`), and 2-RX fab package at a new path (never `production/`).

---

## 6. Locked Reset Decisions (2026-12-14)

- Eleven standalone semantic domains (`power`, `thermal`, `sequencing`, `rf_chain`, `if_adc`, `supply_noise`, `layout`, `clocks`, `digital_io`, `spurs`, `bringup`) plus `system`; no `NN_` prefixes; thermal separate from power.
- Old tree and 54 retired/1-RX/old-analysis test files move to `archive/` during porting and are deleted once `brd-11` is accepted (`pre-reset-2026-12-14` tag preserved). Survey models are ported and re-checked; deep dives are new work built on the breadth models.
- Prototype is the rail-voltage slice in `analysis/power/` with Gate A (breadth) and Gate B (P10 headroom deep dive).
- **Power↔thermal decoupling (Option A):** `power/` does **not** consume `thermal.yaml`; it evaluates FPGA static current at 100 °C rated junction and divider/passive TCR at `ambient` (`0–70 °C`) plus a fixed `rated_bound` component-rating corner, while `thermal/` consumes `power.dissipation` and asserts FPGA `Tj <= 100 °C` and every BOM part's temperature rating. Strictly acyclic at both quantity and domain/file level.
- Co-located domain tests (`analysis/<domain>/tests/`); top-level `spec/`; per-owner `analysis/_shared/handover/<owner>.yaml`.
- **Two-layer simulation architecture:** `analysis/_shared/sim/` holds only shared, engine-organized building blocks (`cache.py` for SPICE/RF/EM hashing, `spice/` with regime-specific libraries `regulators_dc.lib` / future `regulators_seq.lib` / `regulators_ac.lib` + runner + vendor model index, and `rf/` for future Touchstone & openEMS stackup helpers). Each domain owns focused block testbenches under `sim/` or `deep/<topic>/` (never one monolithic full-board SPICE deck) and lists only the exact shared sim files it consumes in `freshness.yaml` to avoid cross-domain staleness cascades.
- Parts decks 13 and 14 move to `parts/reports/{decisions,availability}/`, keep `tools/build_report.py` and `docs/design-review-decks.md`, and deck 13 snapshots its static inputs (including the 1-RX appendix). `19_schematic_changes` is archived (`docs/board-changes.md` is the record).
- Deck template tracked at `tools/templates/CPSL@Duke_Template.pptx`; `reports/temp/` moved to `reports/archive/temp/`; `runs/` kept except `runs/fnd-01/fw/` and `runs/fnd-06/scratch/`; **4 boards**.
- **Per-directive two-review audit & dual calibration (two-review rule, 2026-12-18):** Every Step 4 (`brd-01`..`brd-10`, `brd-12`) and Step 5 (`dep-01`..`dep-N`) directive passes two independent read-only reviews with different focus (numbers traced to sources; steps, acceptance and report), recorded in `analysis/<domain>/audit.yaml` and checked by `tools/audit.py`, each doing — (1) rubric checklist + (2) adversarial physics spot-check of 3–4 highest-risk rows **plus 2–3 randomly sampled `Meets` rows** against live `kicad/` netlist, raw PDF pages, and characteristic time/frequency scales — before being marked `done`. Calibrated on undisclosed defects (tracking recall & false-positive rate) once on `power/` (Step 3) and once on `rf_chain/` (Step 4). Step 4 executes in topological waves, and `brd-11` performs the final wave convergence sweep and cross-domain consistency audit.
- **Order-gate finding disposition & bring-up plan:** Zero un-dispositioned non-closed findings may remain before Step 6 `build`/order; every finding with `status != "closed"` not resolved by Schematic Change List #1 receives an explicit user-approved `disposition` (`accept_risk`, `verify_on_bringup`, or `deferred_post_rev1`), and all `verify_on_bringup` items feed the bench-verification section of `docs/bringup-procedure.md`.
- **Severity (2026-12-15):** the A/B/C scale stays; A now means "damages the board, or it will not work without rework", foreseeable handling included, with a one-line reason. The Depth Backlog ranks on it.
- **Evaluations register (2026-12-15):** the planned evaluations live in `spec/evaluations.yaml`, not in a goal file, and are checked against the results (§5 Step 4).
- **User sign-off on the pattern (2026-12-15):** `brd-01` and `brd-07` are `Accept: user`, because their reports set the pattern for the other domains. So are `brd-11` (the ranked backlog) and `brd-13` (it deletes `archive/`).
- **Parallel lanes (2026-12-15):** Wave 2c (after 2026-12-18; `brd-08` with `brd-09`), and `brd-03` with `brd-10` in Wave 4, are drafted in parallel lanes (`tools/lane.py`, §5 Step 4) and land one at a time in the main checkout; the rest run one after the other.
- **`spurs` after `supply_noise` (2026-12-15):** `brd-10` moved from Wave 3 to the end of Wave 4, so it has real levels to judge. The schedule lives in the goal file's `## Waves` table, not in `tools/lane.py`.
- Merged parts/rf-review/analysis stack lands in `falcon_development` via one PR; Steps 1–3 run on branch `reset`.

- **Checks enforced by tools, not prompts (2026-12-18):** how a directive is carried out is checked by commands, in a lane or in series, by Claude or Antigravity: `tools/steps.py` (a commit `<id> step N` per step), the lane gate, test guards, typed finding `sources:`, the cardkit report checks and `tools/audit.py`. The brief is `docs/lane-brief.md`.
- **Two reviewers, a conditional second round (2026-12-18):** one round of two read-only reviewers with different focus; fixes limited to numbers, ratings, sources and missing evidence; a second round only when a number, rating or source gap was found; cosmetic report gaps go to a cardkit note.
- **Test scope (2026-12-18):** every model imported by a test; one `@pytest.mark.handcheck("<EVAL-ID>")` test per evaluation that uses nothing from the domain's models; no tests on card layout or finding wording (cardkit owns them); about 15 to 30 tests per domain as a guide.
- **Earlier domains skipped (2026-12-18):** `power`, `layout` and `thermal` (directives `brd-01`, `brd-07`, `brd-02`) were finished before the checks; `spec/gates.yaml` lists them and the test, finding and audit guards skip them. Only the user adds to that list.
- **Cost recorded per directive (2026-12-18):** `tools/usage.py <id> --record` writes tokens per model and wall clock into the directive's result at finish.
- **Resume from the first uncommitted step (2026-12-18):** friday issue `davidmhunt/friday#39` asks for `friday:execute` to resume from the first step with no commit. Until then `tools/steps.py` is the check.

---

## 7. Open Engineering Decisions (Yours)

| Status | Decision | Needed By | Declared Breadth Baseline / Fallback |
|---|---|---|---|
| [x] 2026-12-15 | **Controlled-impedance stackup:** JLC's standard 6-layer 1.6 mm stackup. It sets RF trace `Z0`, `ε_eff`, and line loss feeding `rf_chain` and `supply_noise`. | **Before `brd-07` (`layout`, Wave 1)** | **`JLC06161H-3313`** (JLCPCB 6-layer 1.6 mm: 1 oz outer / 0.5 oz inner, L1–L2 / L5–L6 prepreg 3313 `0.0994 mm`, `ε_r = 4.1`; `docs/references/jlc-impedance-2026-12-15.md`); `brd-07` flags mismatch vs. `kicad/fmcw3.kicad_pcb`'s hand-entered upstream stackup until Step 6 `build`. |
| [x] 2026-12-15 (Breadth cases) | **Housing & airflow:** still air as the pessimistic case, and a vented case, the likely one on the drone; the housing itself stays open. Sets every part's local temperature and cooling feasibility. | **Before `brd-02` (`thermal`)** | Open-bench still air (`h = 10 W/m²·K`) primary + vented/forced (`h = 20 W/m²·K`) sensitivity in `analysis/_shared/corners.yaml` so `brd-02` does not block Wave 3–4 if final enclosure is still TBD. |
| [x] 2026-12-15 (Breadth cases) | **PLL PFD frequency:** Breadth judges the as-built 40 MHz (above ADF4158's 32 MHz limit) as the main case and 20 MHz as a special case. This replaces the 20 MHz "for now" of 2026-12-03; the final rate is a Step 5 choice. | **Before `brd-08` (`clocks`)** | Both cases evaluated; the 40 MHz gap goes to the Depth Backlog; lock the final choice in `docs/firmware-requirements.md`. |
| [x] 2026-12-29 (Breadth assumptions) | **Link budget direction:** the analyses produce the board specification for the user's link budget, not the reverse; range, target, antennas and the chirp stay the user's. Held for verdicts, each with a published sweep: TX-to-RX isolation 40 dB (20–60 dB), antenna VSWR 2:1 (1.0–3.0:1), a 1 ms reference ramp over 300 MHz, leakage path 0.3 m typ / 3 m worst. | **Before `brd-11` (`system`)** | `spec/targets.yaml` entries `status: assumed`; `docs/board-parameters.md` states what the board tolerates in each. |
| [x] 2026-12-29 | **Regulatory position:** power is cleared by the user and not judged. The only concern is restricted and protected bands: the 5.60–5.65 GHz weather-radar band and the 5.895–5.925 GHz ITS band at the sweep edges, and harmonics in the 47 CFR 15.205 restricted bands. | **Before `brd-11` (`system`)** | `spec/regulatory.md` rewritten from the eCFR text (brd-11 step 2); `brd-11` reports the largest chirp clear of each band edge and the harmonic levels against 15.209. |
| [ ] | **TX power:** 23.6 dBm typical vs. 24.4 dBm required (finding R16) — accept or adjust pad/gain? | **At `brd-11` / Step 5 Design Review** | Flag against 24.4 dBm REQ-04; evaluate pad/gain options in Depth if selected. |
| [ ] | **Self-contained project libraries (raised 2026-12-18):** the schematic and board name upstream libraries (`fmcw3-rescue`, `LT6232`, `LMR51420`, `Footprints`, `Housings_*`, …) that `kicad/sym-lib-table` and `kicad/fp-lib-table` do not list (only `fmcw3`), giving about 531 symbol and 339 footprint library warnings in ERC on any machine. Move every used symbol and footprint into project libraries and point the schematic at them, or keep them embedded and accept the warnings. A `kicad/` edit, so yours. | **Before Step 6 (`changes` / `build`)** | Accepted as an environment setting, not a design fault (`analysis/layout/dispositions.yaml`, `brd-07`): the netlist and analyses use the embedded copies, and LAY-01 checks board footprints against the netlist. |
| [ ] | **Physical & order choices:** antennas, RF u.FL tap placement & rail isolation option (a/b/c) from `brd-12`, TX 11.6 GHz harmonic filter footprint, GPLv3 licence comfort. | **Before Step 6 (`changes` / `build`)** | Keep as-built schematic footprints during Breadth/Depth; apply chosen additions in Change Pass 1 (`changes`) and `build`. |

---

## 8. Keeping Docs Current

| Document | Owns | Updated When |
|---|---|---|
| `PLAN.md` | Scope, architecture, rules, order of work, gates | Any step, gate, rule, or board strategy changes |
| `STATUS.md` | Current state, waiting on user, live snapshot block (`tools/render_status.py`) | Every gate, order, or accepted directive (`tests/test_status.py` checks snapshot sync on non-lane branches) |
| `CLAUDE.md`, `.claude/friday.json` | Agent rules & command conventions | Same commit that changes a rule or path |
| `MANUAL.md` | Every tool, script & `./run` mode | Same commit that adds, changes, or retires a tool |
| `analysis/README.md`, `analysis/INDEX.md` | Analysis layout, rules, live domain status | Step 1, then generated by `tools/analyze.py` |
| `analysis/<domain>/README.md` | Per-domain runbook & what-if examples | By the owning agent; verified by its check |
| `docs/analysis-rubric.md` | Breadth & depth review rubric | Step 2, and whenever an audit catches a new error class |
| `spec/evaluations.yaml` | Every planned evaluation: id, domain, directive, method, findings | The user adds, drops or rewords one |
| `docs/evaluations.md` | Generated status of every planned evaluation | Generated by `tools/evaluations.py` and `tools/analyze.py` |
| `docs/bringup-procedure.md` | Generated staged first-power-up procedure & bench-verification checklist (`bringup`) | Generated at `brd-12`, updated with `verify_on_bringup` items at Step 5, regenerated after Step 6 layout pass |
| `docs/history/` | Superseded plans, audits, historical notes, and the finished, superseded and shelved friday goals and directives (`docs/history/{goals,directives}/`, moved 2026-12-15) | Append-only |

A live-doc read-through closes Steps 0, 1, 2, `brd-11`, and Step 5, backed by `tests/test_docs_paths.py`.

---

## Changing This Plan

Edit `PLAN.md` when a step, gate, rule, or board strategy changes, tick each box as it lands, and update the **As of** date. Day-to-day state belongs in `STATUS.md`.

---

## Appendix A: Hand-Over Contract (`analysis/_shared/handover/<owner>.yaml`)

The 10 physics domains publish their cross-domain outputs and `REQ-01..11` / board-parameter summaries in `analysis/_shared/handover/<owner>.yaml`; `bringup` is the 11th standalone domain, consuming hand-overs and generating `docs/bringup-procedure.md` without publishing a hand-over file (`system` reads published hand-overs, `analysis/index.yaml`, and `spec/findings.yaml` under Rule 1 rather than reading sibling `sim/survey.json` files).

| Hand-over | Owner File | Form | Consumed By |
|---|---|---|---|
| Rail voltage at each pin (typ/min/max per case, bead drop, limits) | `power.yaml` | table `(rail, part)` | `clocks`, `digital_io`, `rf_chain`, `if_adc`, `supply_noise`, `bringup`, `system` |
| Rail set point by case | `power.yaml` | table `(rail, case)` | `sequencing`, `if_adc`, `supply_noise`, `bringup`, `system` |
| LDO headroom margins by regulator & case | `power.yaml` | table `(regulator, case)` | `supply_noise`, `system` |
| Rail load current | `power.yaml` | table | `sequencing`, `supply_noise`, `bringup`, `system` |
| Buck operating point (f_sw, min on-time, fold-back, ripple I, L, derated C) | `power.yaml` | table per buck | `if_adc`, `supply_noise`, `spurs`, `system` |
| 12 V input capacitance; output capacitance and ESR at each regulator, derated | `power.yaml` | min / typ / max | `sequencing`, `supply_noise`, `system` |
| Regulator step response | `power.yaml` | table | `supply_noise`, `system` |
| Dissipation per part | `power.yaml` | table per case | `thermal`, `system` |
| Shared simulation building blocks (cache, SPICE regime libs, RF/EM helpers) | `_shared/sim/` (shared library, not a domain hand-over) | `cache.py`, `spice/{runner.py,regulators_dc.lib,...}`, `rf/` | `power`, `sequencing`, `supply_noise`, `if_adc`, `rf_chain`, `spurs`, `layout` |
| Local temperature per part; FPGA junction temperature; BOM rating checks | `thermal.yaml` | table | `sequencing`, `rf_chain`, `if_adc`, `system` |
| Clock frequencies (USB, FT2232H and FPGA clocks included), PFD rate, chirp timing, PLL loop transfer, intrinsic phase noise, clock jitter at the ADC, PLL spur positions (and levels where the datasheet gives one) & probe levels | `clocks.yaml` | table / scalars | `if_adc`, `spurs`, `supply_noise`, `bringup`, `system` |
| FPGA bank VCCO, config/JTAG/USB/SD throughput, enable/reset/PG polarity & interface summary | `digital_io.yaml` | table | `bringup`, `system` |
| Line loss, Z0, ε_eff per RF segment; via loss; 12 V trace inductance | `layout.yaml` | table | `rf_chain`, `supply_noise`, `system` |
| Front end: gain & NF per channel/case; mixer core | `rf_chain.yaml` | table | `if_adc`, `supply_noise`, `system` |
| TX power and harmonic levels at connector | `rf_chain.yaml` | typ / high / low | `system`, `if_adc`, `supply_noise`, `spurs` |
| TX→RX leakage (delay, beat, slope, isolation) | `rf_chain.yaml` | table | `if_adc`, `supply_noise`, `spurs`, `system` |
| Mixer IF source impedance & level | `rf_chain.yaml` | scalars | `if_adc`, `system` |
| Spur table (clocks/bucks/USB/PFD harmonics vs IF & RF bands, 11.6 GHz TX 2nd) | `spurs.yaml` | table | `system` |
| IF gain vs. frequency; response, rate and word widths of the as-built decimator | `if_adc.yaml` | table | `supply_noise`, `spurs`, `system` |
| Mixer-chain noise figure | `if_adc.yaml` | table per case | `supply_noise`, `system` |
| Ripple on 10 V tune rail & sensitive supply pins (incl. clock-supply folding); the spur each tone makes on the TX (dBc) and in the decimated output (dBm) | `supply_noise.yaml` | typ / bound | `sequencing`, `spurs`, `system` |
| Power-up/down ramp, supervisor, cross-rail sequencing compliance & `safe_powered_states` (partial/isolated rail states) | `sequencing.yaml` | table | `bringup`, `system` |

*Strict domain-level DAG (Rule 5 Option A):* `power` does **not** consume `thermal.yaml` (it uses fixed `ambient` + `rated_bound` temperature corners; `thermal` asserts FPGA `Tj <= 100 °C` and BOM part ratings). Upstream waves flow strictly one way (`power`/`layout` [Wave 1] → `thermal`/`clocks`/`digital_io` [Wave 2] → `rf_chain` [Wave 3] → `if_adc` → `supply_noise` → `sequencing`/`spurs` [Wave 4] → `bringup` [Wave 5] → `system` [Wave 6]).

*Known open couplings stated (not closed) at breadth:* PA operating point from `rf_chain` is not fed back into `thermal`; U45 self-dissipation is not folded into its local temperature.

---

## Appendix B: Review Rubric Seed (`docs/analysis-rubric.md`)

Error classes actually caught in `docs/analysis-audit-2026-12-08.md`, `docs/analysis-audit-2026-12-12.md`, and `format_trial/PROGRESS.md`:

| Category | Defects Checked For |
|---|---|
| **Corners** | Worst corner assumed instead of searched · search on intermediate quantity · part evaluated electrically above rated temperature · defined tolerance omitted · placeholder carrying spread absent from corner table · "worst" better than typical |
| **Limits** | Wrong rail/net behind a limit · wrong limit type (abs max vs. recommended vs. typical-only) · datasheet curve applied at wrong operating condition · "Meets" claimed while governing condition is unresolved |
| **Models** | Clamp or validity edge shown as result (must say *"at least X"*) · code artefact · truncated or unsettled transient taken as steady value · small-signal model used past linear range · most favourable source taken as typical · missing or mismatched outside anchor · missing data silently treated as zero · subset of a node reported as the full node |
| **Severity** | Rated by margin instead of consequence · A without a reason that names what breaks · one consequence rated differently in two domains · unscreened failure rated below its worst credible consequence |
| **Coverage & Data** | Simulated circuit never judged · subject hand-listed instead of selected from netlist · data leaked from another board or case set · two different numbers for one quantity · upstream change shifting downstream headlines silently · stale build accepted |
| **Tests** | "By-hand" test calling the model's own function · test pinning a conclusion instead of checking physics · test mutating tracked files |
| **Presentation** | Corner label or prose contradicting data · unit/format slip (e.g. `×100` percent) · reference or wait labelled `Gap` · evidence dropped during format change · inaccurate log statement |
