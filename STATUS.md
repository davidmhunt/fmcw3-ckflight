# Project status

**As of 2026-12-18.** Current state across goals, analyses, purchases, and decisions waiting on you.
The plan of record (architecture, rules, waves, open engineering decisions, gates) is [`PLAN.md`](PLAN.md);
live directive state comes from `friday status`; the change record is [`docs/board-changes.md`](docs/board-changes.md);
part choices and the purchase list are [`docs/par-03-choices.md`](docs/par-03-choices.md).

- **Active board:** **2-RX** (`kicad/`, LTC2292 ADC + LP5907 at U39; schematic changes of `par-04`, `par-12`, `par-17`, `par-20` applied; PCB layout waits for Step 6; **4 boards**).
- **Shelved board:** **1-RX** (`kicad-1rx/`, shelved 2026-12-08, frozen; `docs/history/goals/rx1-shelved.md`).
- **Requirements:** `REQ-01`..`REQ-11` in [`docs/requirements.md`](docs/requirements.md) (`5.60–5.90 GHz`, IF `20 kHz–2 MHz` / `3 MHz` stretch, `24.4 dBm`, `0–70 °C` / `-40–85 °C` goal, `12 V ±5 %`, `10–20 mm` edge growth, 4 boards); derived limits in `spec/limits.yaml`; provisional board link-budget outputs in [`docs/board-parameters.md`](docs/board-parameters.md).

## Live snapshot

<!-- status:begin -->
*Generated from `docs/goals/`, `docs/directives/`, `analysis/index.yaml`, `spec/evaluations.yaml`, and `spec/findings.yaml` by `tools/render_status.py` — do not edit this block by hand.*

### Live goals

| Goal | Status | Directives |
|---|---|---|
| [`analysis-breadth`](docs/goals/analysis-breadth.md) | running | 6/15 done |
| [`build`](docs/goals/build.md) | blocked: par-19 | 0/3 done |

Finished, superseded, and shelved goals live in [`docs/history/README.md`](docs/history/README.md).

### Analysis & findings snapshot

| Register | Snapshot | Details |
|---|---|---|
| Domains (`analysis/index.yaml`) | 12 domains (5 breadth, 7 empty); 462 survey rows (239 flagged); 5/11 audited | [`analysis/INDEX.md`](analysis/INDEX.md) |
| Evaluations (`spec/evaluations.yaml`) | 86 planned evaluations: 8 done, 30 flagged, 0 not evaluated, 48 planned | [`docs/evaluations.md`](docs/evaluations.md) |
| Findings (`spec/findings.yaml`) | 112 findings (63 open, 35 confirmed, 10 corrected, 4 closed) — severity A: 3, B: 56, C: 53 — 108 non-closed without Step 5 disposition | [`docs/findings.md`](docs/findings.md) |
<!-- status:end -->

## Where we are

| Step | Scope | State |
|---|---|---|
| **0–3** | Parts close-out (`pre-reset-2026-12-14`), repo reset, `analysis/power/` prototype slice (58 rows, 19 flagged, `P10` headroom deep dive), Option A cycle removal, audit-prevention guards, blind `verifier` calibration (`4/4` recall, `0/24` FP) | **done 2026-12-14/15** (merged into `falcon_development`) |
| **4** | **Breadth** (`analysis-breadth`, `brd-01`..`brd-13` on branch `friday/analysis-breadth`): 11 standalone domains in waves (`## Waves` in [`docs/goals/analysis-breadth.md`](docs/goals/analysis-breadth.md)), `system` (`brd-11`) convergence sweep & ranked Depth Backlog, and `brd-13` close-out removing `archive/` | **active — `brd-01` (`power`) is next** (goal & directives approved 2026-12-15) |
| **5** | **Depth** (`analysis-depth`): deep dives selected from the Breadth backlog, Order-Gate finding dispositions, `docs/bringup-procedure.md` bench checklist, `docs/firmware-requirements.md`, Schematic Change List #1 | not planned yet |
| **6** | **Changes & Build** (`changes`, `build`, 2-RX only): apply accepted schematic changes, re-verify via `tools/analyze.py --all`, outline resize, single layout pass, post-layout checks, ordering BOMs, fab package | not planned (`build` holds `par-18`, `par-05`; `par-19` superseded) |

No layout work (`Update PCB`, `par-18`) runs before Step 6's first change pass. Layout notes from `par-12` and `par-17` stay in `runs/<id>/notes.md` for `par-18`.

## Waiting on you

1. **Directives to review:** None right now (`analysis-breadth` `brd-01`..`brd-13` approved 2026-12-15; `brd-01` and `brd-07` are marked for your report review as they set the Step 4 pattern).
2. **Purchases (4 boards, ordered 2026-12-14):**
   - **In transit (JLC global sourcing `COB202612150136857`, ETA `2027-01-07`):** 17 baluns, 4 `LTC2292`, 3 `ADL5802` (6 total with 3 held), 4 `PJ-102AH`, 6 `PL133-37TI-R`.
   - **In JLC library (complete):** 4 `HMC431LP4E`, 8 `MLG1005S0N6BT000`, `U30` (`XC7A100T-1FTG256I`, bought 2026-12-08).
   - **Awaiting quote / decision:** 1 `LT6232CGN#PBF` on JLC pre-order (awaiting quote; 3 held + 1 pre-order = 4 boards, no spare `U45`).
   - **Left to buy:** 15 `CONSMA003.062` SMAs from DigiKey (`./run parts/sourcing_routes.py` generates the latest order pack in `parts/out/orders/<date>/`). All inventory is tracked in `parts/inventory.csv`.
3. **Open engineering decisions:** Tracked in one place at [`PLAN.md` §7](PLAN.md#7-open-engineering-decisions-yours).
   - **Locked for Step 4 on 2026-12-15:** stackup (`JLC06161H-3313`, [`docs/references/jlc-impedance-2026-12-15.md`](docs/references/jlc-impedance-2026-12-15.md)), cooling Breadth cases (still air `10 W/m²·K` + vented case `20 W/m²·K`), PLL PFD Breadth cases (as-built `40 MHz` main + `20 MHz` special case).
   - **Still needed before `brd-11` (`system`) / Step 5:** link-budget placeholders (TX-to-RX isolation, antenna gain/VSWR, target/range, chirp, spur limit), regulatory position (`spec/regulatory.md`), TX power shortfall (`R16`), final housing & PLL PFD rate, and Step 6 physical/test-point/filter/GPLv3 choices.
4. **To fetch:** the ST `LD39200` SPICE model ([`docs/user-fetch.md`](docs/user-fetch.md)). Until then the stability of those regulators (`P36`) stays flagged; a bench step would also settle it.
5. **LTspice installer copy (decide):** ADI replaced the LTspice installer at the same URL on 2026-12-01. `software/manifest.yaml` now pins the new sha256 (`33b68384...`). Another swap will fail the `fmcw3-sim` image build. Decide whether to keep a copy of the installer.
6. **Simulation image not yet swapped (brd-15):**
   - `fmcw3-sim:candidate` is the pinned build: Ubuntu snapshot, hashed pip and openEMS build dependencies, and the openEMS commit.
   - `fmcw3-sim:latest` is still the unpinned 2026-11-20 image, because brd-15 compared only `fmcw3-tools`.
   - Swapping it needs a sim comparison run, for example the sim-marked tests and one openEMS case on both images. Say if you want that run before the depth goal. Until then, `--sim` runs use the old image.
7. **Findings to review (severities applied by the rubric, marked for you).** Details are in `docs/findings.md`.
   - **Wave 2c, brd-08 clocks:**
     - **R2 B:** the PLL loop is unstable at the as-built chirp start, typical case; the band is stable.
     - **N1 B, N2 B:** VCO band and tuning, and the PFD at 40 MHz is above the 32 MHz limit.
     - **N4 B:** ADC clock and REFIN above their absolute maximum / AVDD.
     - **CK1 B:** Y1 at 55 ppm vs the FT2232H's 30 ppm.
     - **CK2 C:** chirp flyback does not settle.
     - **CK3 B (raised from C in review):** Y2 can sit above the ADC's maximum fs, and C308 is under the TCXO's minimum.
     - **CK4 C:** charge-pump and CSR settings.
     - **The CLK-09 stray capacitance is an unsourced assumption:** 3 pF typical (A-STRAY).
     - **CLK-07 has no spur limit:** REQ-11 `spur_limit_dbm` is yours to set.
   - **Wave 2c, brd-09 digital_io:**
     - **IO1 B, IO4 B, IO6 B:** you confirmed these.
     - **IO2 B:** could be C by consequence (53 mV over the recommended VIN, inside the absolute maximum).
     - **IO3 C, IO5 C.**
     - **P7 B:** you decided this on 2026-12-18.
     - **P30 C:** corrected.

## History

Pre-reset `analysis` headlines (`ana-01`..`ana-05`) and the 2026-12-01..2026-12-08 decision log were archived to [`docs/history/pre-reset-status-2026-12-14.md`](docs/history/pre-reset-status-2026-12-14.md). All finished, superseded, and shelved goals and directives are indexed in [`docs/history/README.md`](docs/history/README.md).

## Keeping this page current

- Refresh the live snapshot block whenever goals, directives, domains, evaluations, or findings change: `./run uv run python tools/render_status.py` (`--check` verifies in `tests/test_status.py`, auto-skipped inside `.lanes/` worktrees).
- Update the **As of** date and *"Waiting on you"* when an order is placed, a decision in `PLAN.md` §7 is made, or a milestone shifts.
