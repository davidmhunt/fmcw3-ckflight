# Engineering Analysis Review Rubric (`docs/analysis-rubric.md`)

**Locked at Step 2 (`analysis/power/` prototype) and hardened at Step 3.** Every breadth domain (`brd-01`..`brd-12`, covering all 11 standalone domains plus `system`) and every
deep dive (`dep-01`..`dep-N`) is audited **per directive** (before being marked `done`) by two independent
read-only reviews (different focus; a second round only after a number, rating or source gap, recorded in `audit.yaml`, `tools/audit.py`), each running two passes:
1. **Rubric checklist pass** (Sections 1–3 below), and
2. **Adversarial physics spot-check** — before trusting the author's prose, select **3–4 highest-risk/flagged rows or circuits PLUS 2–3 randomly sampled `Meets` rows (all `Meets` rows if `< 3`)** and independently verify them directly against the live `kicad/` netlist (pin connectivity & fitted MPN/footprint), raw local PDF datasheet pages (`datasheets/files/`), and characteristic time/frequency scales (`τ`, `f_sw`, active signal bands, including verifying declared `max_tau_s` against `.cir` RC time constants).

---

## 1. Automated Gate (Must Pass First)

Before manual/rubric inspection, a domain MUST pass all automated guards with zero errors and a clean git tree:

```bash
# Step 4 Breadth directives (add --no-placeholders at brd-11):
./run uv run python tools/analyze.py --check --breadth-only --strict-numbers <domain>
# Step 5 Depth directives (omit --breadth-only):
./run uv run python tools/analyze.py --check --strict-numbers <domain>
# Mandatory repo-wide guards (both Step 4 and Step 5):
./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/<domain>/tests -q
```

Automated checks enforce `PLAN.md` Rules 1–6, 8 (structural `deep/` & `raised_by:`), 9 (`needs_depth` & `spec/findings.yaml` IDs), 10 (`cardkit`-only reporting), 11 (read-only tests & `@pytest.mark.sim`), and 12 (live doc paths).

---

## 2. Domain Architecture & Authoring Standards (Prototype-Locked)

### 2.1 Modular Per-Domain Layout
- `survey.py` is a **thin assembler** only: loads inputs (`netlist.py`, `corners.yaml`, `spec/`, consumed hand-overs), invokes pure physics modules under `models/`, delegates presentation tables & Rule 9/hand-over builders to `views.py`, and writes `sim/survey.json` + `analysis/_shared/handover/<domain>.yaml`.
- `models/` holds **pure, independently unit-testable functions** (one file per sub-topic, ~100–250 lines each) that never write to disk unless explicitly passed `write_files=True`.
- `views.py` separates presentation tables and hand-over serialization cleanly from physics.
- `diagrams.py` generates KiCad crops (`tools/pictures.py`) and netlist/block diagrams into gitignored `build/fig/`, refreshing mtimes cleanly after `sim/*.json` is written so `cardkit` freshness never false-positives.
- `deep/<topic>/` stays empty during Step 4 Breadth (except Step 2's prototype `power/deep/headroom/`), and in Step 5 holds focused block simulations and trade-study models derived directly from the domain's breadth models (Rule 8).

### 2.2 Two-Layer Shared Simulation Architecture (`analysis/_shared/sim/`)
- **`analysis/_shared/sim/` holds building blocks only:**
  - `cache.py` — simulator-agnostic SHA-256 content-hash cache + atomic sorted JSON (`ngspice`, LTspice, `scikit-rf`, `openEMS`).
  - `spice/` — deterministic runners (`run_ngspice_op`, `run_ngspice_tran`), vendor `.mod`/`.lib` path index (`VENDOR_MODELS`), and **regime-specific** subcircuit libraries (`regulators_dc.lib`, future `regulators_seq.lib`, `regulators_ac.lib`).
  - `rf/` — shared Touchstone S-parameter loaders and 6-layer stackup/EM helpers for `rf_chain`, `spurs`, and `layout`.
- **Domains own focused block testbenches** under `analysis/<domain>/sim/` or `deep/<topic>/` — never build one monolithic full-board SPICE deck across incompatible regimes.
- **Explicit `freshness.yaml` scoping:** List ONLY the exact shared simulation files the domain actually consumes (e.g., `../_shared/sim/spice/regulators_dc.lib`, never a wildcard `../_shared/sim/**`) so adding new libraries for other domains never triggers cross-domain staleness cascades (Rule 4).
- **Do not force synthetic SPICE onto analytical domains:** Use SPICE where circuit coupling matters (`power`, `sequencing`, `supply_noise`, `if_adc`); use `scikit-rf` / `openEMS` for `rf_chain`/`spurs`/`layout`; use pure Python physics + board/netlist diagrams for `thermal`, `clocks`, `digital_io`, `system`.
- **The same holds for every shared input:** `freshness.yaml` names each `_shared/` and `spec/` file (a test rejects wildcards and unlisted `_shared` imports). Add a part family as a new file under `_shared/parts/`; `ALL_TABLES` finds it, so no shared file changes.
- **Parallel lanes:** a domain drafted in a lane changes only the files `PLAN.md` §5 Step 4 "Lanes" gives it; the audit runs in the main checkout after `tools/lane.py land`.

### 2.3 Reporting, Priority Ordering & Traceability (`tools/cardkit/`)
- **Lead with what needs attention, keep full detail for everything:**
  - Upfront executive sections appear in order across HTML, PPTX, and XeLaTeX PDF: (1) Scope & System Context, (2) Overview Map (PPTX), (3) **Attention Required** (every `Gap`, `Marginal`, `Decision needed`, with `row_next_steps:` per-row overrides when one card spans multiple findings), (4) **Deep-Dive Recommendations** (traced back to `raised_by` rows and finding IDs), (5) **Decisions Needed** & **Proposed Changes** (data-templated so they never contradict completed deep dives), (6) Full Survey Table (flagged rows first, full coverage retained).
  - Inside every card's verdict section, flagged rows appear first, followed by **all `Meets` and `Information` rows with full arithmetic preserved** (never silently omitted).
- **Deep-dive traceability & live Proposed Changes:** Every `kind: deep_dive` card MUST specify `raised_by:`, `findings:`, `moved:`, `dd_verdict:` (concrete recommendation), `next_step:`, and `changes:` (stating that `kicad/` has not been modified yet). Its recommendation must appear on the deep-dive verdict slide/section, in the upfront **Deep-Dive Recommendations** summary, AND in `proposed_changes:` using live `{data: ...}` / `{row: ...}` templates (combining Breadth-flagged items tagged `[Breadth -> Depth]` with Depth-verified changes tagged `[Depth ...]`) so `Proposed Changes and Action Plan` never displays stale register prose.
- **Visuals & equations:** Every card includes a schematic/circuit/connection visual (`kicad`, `asc`, `image`, or `formula`) with exact KiCad board refdes colored Blue and assumptions colored Orange, plus LaTeX equations (`equations:`) rendered natively in PDF and via mathtext PNG in HTML and PPTX.
- **Slide-density guardrails:** Keep every `groups:` column and `kind: survey` card to **≤ 7 rows**, provide concise `short_labels:` for every row, and use `{data: ...}` / `{row: ...}` / `{expr: ...}` templates everywhere so `--strict-numbers` passes with zero warnings.

### 2.4 Rule 9 Wide-Band `Marginal` Triage Policy
- Breadth flags any row with margin `< 10 %` of band/limit or `< 3 dB`, out-of-range, unmodeled, or uncertainty > margin (`needs_depth: true` + valid `finding:` ID in `spec/findings.yaml`).
- On asymmetric wide-band limits (e.g., `3.0..10.0 V` where `+143 mV` is `2 %` of a `7 V` band, or `-40..125 °C` where `10 %` is `16.5 °C`), Breadth still flags conservatively so nothing slips through — a domain author may close a benign wide-band `Marginal` row during triage with an explicit `row_no_follow:` (preferred on multi-row cards) or `no_follow:` engineering justification in `cards.yaml` rather than opening an unnecessary deep dive. Cardkit forbids `no_follow:` / `row_no_follow:` on mandatory-depth finding IDs (`P2, P18, P36, R2, N2, P4, P22, R4, R5, R7, R15, I9`).

---

## 3. Defect Checklist (Independent Verifier Audit)

Every item below comes from real defects caught in prior board audits (`docs/history/analysis-audit-2026-12-08.md`, `docs/history/analysis-audit-2026-12-12.md`, `format_trial/PROGRESS.md`) and Step 2 prototyping.

### A. Corners & Tolerance Search
- [ ] **No assumed worst corner:** Extremes are searched exhaustively over sign combinations (`analysis_kit.worst_case`) rather than guessed.
- [ ] **Search on the final quantity:** Never take worst-case of an intermediate variable and plug it blindly into a non-monotonic downstream formula.
- [ ] **Component temperature ratings enforced:** Parts are never evaluated electrically above their rated temperature without explicit clamping AND a flagged validity/thermal finding (e.g., `155 °C` clamp on `0402WGF` with `T1`).
- [ ] **All defined tolerances included:** Resistor tolerance + TCR, regulator reference accuracy + `I_FB`/`I_ADJ` leakage, bead initial vs post-test DCR, capacitor DC-bias derating, and input supply `±5 %` (`REQ-06`).
- [ ] **Placeholder uncertainty visible:** Any row consuming a `placeholder: true` hand-over propagates `placeholder: true` (Rule 3) and names the upstream placeholder explicitly.
- [ ] **Monotonic sanity:** Worst-case value is never better than typical; min ≤ typ ≤ max.

### B. Limits & Datasheet Grounding (Rule 7)
- [ ] **PDF-verified from `datasheets/files/`:** Every limit, test condition, leakage current, and thermal resistance is verified directly from the local PDF (1-indexed PDF page recorded in `analysis/_shared/parts/` and `coverage.yaml`) — zero blind copying from `archive/`.
- [ ] **Right rail / net / pin behind every limit:** Supply pins behind series beads or series resistors (e.g., `FB1–FB14`, `100 Ω` `R22`/`R23`) include the full series drop.
- [ ] **Right limit type:** Recommended operating range distinguished from Electrical Characteristics, Operating Note, Typical-Only, and Absolute Maximum (abs max is never presented as a recommended operating pass bound).
- [ ] **Operating-condition caveats stated:** Whenever a datasheet accuracy spec assumes a condition not met on the board (e.g., `LD39200` `VIN = VOUT + 1.0 V`, `I_ADJ` typical-only with no max), the caveat is stated in `validity_range` and on the card.

### C. Physics Models & Simulations
- [ ] **Clamped / validity-edge values labeled honestly:** Clamped outputs read *"at least X"* or explicitly state *"clamped at 155 °C"* — never presented as an unconstrained physical value.
- [ ] **Settled transients only:** Time-domain SPICE runs start from a valid `.op` (avoiding `uic` LC startup artifacts unless startup is the phenomenon studied) and verify steady-state settling before measuring peaks or ripple.
- [ ] **Missing data never silently zeroed:** Missing datasheets (e.g., `FB4` `BLM18KG221SN1D`, finding `T3`) set `out_of_range:` and flag the row rather than silently assuming `0 mV` with a `Meets` status.
- [ ] **Full node accounting:** Multi-pin supply groups and shared beads account for the total combined load current (e.g., `FB1` carrying `U6 + Y2`, `FB6` carrying `U11 VCC + V_ENABLE`).
- [ ] **Depth external anchor & honest model labeling:** Behavioral SPICE decks built from the same datasheet equations as Python models (e.g., breadth `power_tree.cir` matching analytical set points to `0.00 mV`, or a behavioral LDO using a typed `40 dB` typical SVR parameter) MUST be labeled **solver consistency checks** or **datasheet-calibrated behavioral contrasts** — reserve *"independent verification"* / *"external anchor"* strictly for vendor SPICE/Touchstone models (e.g., Murata `BLM18PG181SN1` inside its `1 MHz–3 GHz` valid range), datasheet curve points at actual operating conditions (e.g., `DS10079 Fig. 9` `85 mV @ 1 A, 125 °C`), closed-form impedance transfer checks, or hardware measurements.
- [ ] **Settling proof & pass/fail physical context:** `uic` is rejected by default unless `startup_transient=True`. Steady-state transient SPICE measurements separate DC operating-point settling (`mode="dc"`: `|mean_2 - mean_1| <= max(1e-4 * |mean|, 1e-6)`) from AC ripple settling (`mode="ripple"`: require `period_s`, align half-windows to exact integer cycles, and assert both DC drift `|mean_2 - mean_1| <= max(0.02 * pp, 1e-9)` and cycle-to-cycle amplitude stability `|pp_2 - pp_1| <= max(0.02 * pp, 1e-9)` so a multi-volt DC bias never swallows sub-mV ripple), plus `max_tau_s` asserting `settle_start >= 5 * max_tau_s` (checked against `.cir` RC time constants by the `verifier`). Simulated ripple/spurs explicitly note whether the frequency falls inside an active signal band (e.g., `REQ-02` `20 kHz – 2 MHz` IF) with hand-off to `supply_noise` / `spurs`.
- [ ] **Curve-aware datasheet table-text check (Step 3/4):** `--strict-numbers` verifies internal consistency between JSON and prose, not PDF transcription accuracy. Tag constants in `analysis/_shared/parts/` with `source_kind` (`table` | `curve` | `derived`); run the automated PDF page check (SI-normalized numeric value + identifying parameter symbol/keyword) on `table`-sourced entries only, inspect `curve`/`derived` entries visually during `verifier` audit, and treat an automated pass as **necessary, not sufficient** (it catches transcription typos and wrong pages, while the `verifier` checks row, condition, and limit type).
- [ ] **Undisclosed seeded-defect verifier calibration (Step 3 & Step 4):** Calibrate the `verifier` prompt on a temporary scratch copy with 3–4 undisclosed defects not named in any repository doc, measuring **both defect recall and false-positive rate** on clean rows — **Step 3 `power/` calibration completed 2026-12-15: 4/4 defect recall (100%) and 0/24 false positives (0%)** across 14 clean flagged + 10 clean `Meets` rows; repeat once more on `rf_chain/` in Step 4 (`brd-04`) to confirm cross-domain reliability.
- [ ] **Severity by consequence (`spec/findings.yaml`):** **A** = damages the board, or it will not work without rework, foreseeable handling (reversed supply, hot-plugging) included; **B** = marginal or outside a datasheet limit; **C** = robustness, performance or bring-up convenience. Check that every finding the directive adds or answers was tested against A on its consequence, whatever its margin; that each A's `severity_reason` names what breaks and the evidence supports it; that an unscreened failure mode is rated by its worst credible consequence; and that no finding is A only because its margin is large or its model is missing.
- [ ] **Depth-backlog ranking & Order-Gate disposition metadata (`spec/findings.yaml`):** Ensure findings entering Step 4 `brd-11` ranking carry `severity`, `fails_at` (`typical` | `worst_case` | `unscreened`), `reversible_after_order`, `blocked_by`, and `fix_cost` (alongside `proposed_change.{cost,gate}` where applicable) so Step 5 deep dives can be ranked objectively across all 11 domains. Before Step 5 closes, enforce **zero un-dispositioned non-closed findings**: every finding with `status != "closed"` (`open`, `confirmed`, `corrected`) not resolved by Schematic Change List #1 must carry a user-approved `disposition` (`accept_risk`, `verify_on_bringup`, or `deferred_post_rev1`) with rationale, and mandatory-depth topics (buck/LDO loop stability `P2`/`P18`/`P36`, PLL loop stability `N1`/`N2`, 12 V hot-plug transient `P4`/`P22`, RF matching & TX-RX isolation `R4`/`R5`/`R7`/`R15`/`I9`) may never be closed via `no_follow:`.

### D. Coverage, Consistency & Freshness
- [ ] **Every planned evaluation really answered (`spec/evaluations.yaml`):** `tools/evaluations.py` proves that each planned evaluation has a linked row; the audit checks that the linked row answers the question asked (all of it, not one part), by the planned method, and that any `method_changes` reason holds.
- [ ] **Audit recorded (two reviews):** `analysis/<domain>/audit.yaml` records, for every evaluation of the domain, what was recomputed or read and `pass`, `fixed` or `finding`, and two independent read-only reviews with different focus (`numbers`: numbers traced to sources; `steps`: steps, acceptance and report). Each review lists the rows it sampled with its own re-derived values. Every gap has a class (`number`, `rating`, `source`, `evidence`, `cosmetic`); a `number`, `rating` or `source` gap needs a recorded second round, and a `cosmetic` gap names the cardkit note it went to. `tools/audit.py --check <domain>` validates the file. Every evaluation that owns a severity A or mandatory-depth finding is among those checked.
- [ ] **No borrowed numbers:** each sampled number is traced to the netlist, the board file, a datasheet page or a model in this domain. A number that can only be traced to an earlier analysis is a defect, even where it is right.
- [ ] **100 % netlist-driven subject coverage:** `coverage.yaml` selects rails/parts/nets from the live `kicad/` netlist with explicit `excluded:` justifications — no hand-picked omission of active parts.
- [ ] **Single truth across Breadth and Depth:** Baseline ("As-Built") numbers in `deep/<topic>/` match `sim/survey.json` within rounding tolerance (zero "two different numbers for one quantity").
- [ ] **Simulated circuits judged:** Every committed SPICE/EM simulation is tied to a `coverage.yaml` row or a `kind: deep_dive` verdict with explicit pass/fail criteria.
- [ ] **No cross-board / archive leakage:** Zero imports or path references to `archive/` or `kicad-1rx/` anywhere in `analysis/` or `tools/` (Rule 7).

### E. Tests (Rule 11)
Guards in `tests/test_architecture.py` (via `tools/test_guards.py`) enforce the hand-check, model-import and no-layout-or-wording rules for every domain not listed in `spec/gates.yaml`.
- [ ] **Independent first-principles hand calculation:** every evaluation of the domain has one test marked `@pytest.mark.handcheck("<EVAL-ID>")` that computes the check from datasheet and netlist values and uses nothing from the domain's `models`.
- [ ] **Every model tested:** each `models/*.py` module is imported by a test of the domain and exercised independently without touching disk.
- [ ] **Test scope:** domain tests never assert on card layout or on the wording of a finding (the cardkit report checks and the findings guards own those). About 15 to 30 tests per domain is a guide, not a limit.
- [ ] **No tracked-file mutation & `@pytest.mark.sim`:** Fast `pytest` never writes tracked files and skips live simulator invocations; live simulator tests carry `@pytest.mark.sim` and pass under `pytest -m sim`.

### F. Presentation & Auditability
- [ ] **Zero stale hand-typed numbers:** `--strict-numbers` passes with zero errors and zero warnings; prose never contradicts tables, charts, or corner labels.
- [ ] **Visual inspection completed:** Rendered PDF pages and PPTX slides are visually inspected for cut-off figures, overlapping legends/labels, overflowing paths, broken equations, and clear recommendation boxes.
