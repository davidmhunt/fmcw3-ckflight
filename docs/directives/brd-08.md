# brd-08: clocks, clock tree, PLL loop, phase noise and chirp
Status: done
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers clocks && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/clocks/tests -q
Hardware: none

## Goal
`analysis/clocks/`, built from an empty folder, screens the clock tree from Y2 through U6 to the FPGA, the ADC
and the ADF4158 reference, the PLL loop of U1, U7 and the VCO U10, its programming as the firmware writes it,
the chirp and the intrinsic phase noise. The as-built 40 MHz PFD is the main case and 20 MHz a special case.
It holds when the nine evaluations below each have a result in `coverage.yaml`, `spec/chirp.yaml` defines the
chirps later domains use, `clocks.yaml` publishes every quantity `if_adc`, `supply_noise`, `spurs` and
`bringup` read from it, and the four findings named below rest on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`. Requirements: REQ-01, REQ-08. Creates: `spec/chirp.yaml`.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| CLK-01 | PLL loop stability as fitted, over the tuning-gain range, at the as-built 40 MHz PFD, with 20 MHz as a special case | linear loop model | calculation | R2†, N2† |
| CLK-02 | PLL programming against the datasheet: PFD limit, cycle-slip bit, charge-pump code, ramp words | register decode | datasheet | CK4 |
| CLK-03 | VCO tuning over 5.60 to 5.90 GHz; chirp linearity, settling and flyback against the repetition rate | loop model | calculation | N1, CK2 |
| CLK-04 | Intrinsic phase noise at the VCO output | noise budget | calculation | - |
| CLK-05 | Clock tree Y2, U6, FPGA, ADC, REFIN as fitted: level and edge at each load | datasheet levels, RC | calculation | N4 |
| CLK-06 | Clock jitter against ADC signal-to-noise at 2 and 3 MHz | arithmetic | calculation | - |
| CLK-07 | PLL spur positions over the chirp | arithmetic | calculation | - |
| CLK-08 | TCXO accuracy, drift and ageing as a range-scale error | arithmetic | calculation | CK3 |
| CLK-09 | USB crystal Y1: load capacitance, start-up margin, drive level and frequency tolerance at the FT2232H | datasheet arithmetic | calculation | CK1 |

† A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot be closed in this step.
<!-- evaluations:end -->

## Steps
1. Shared input, as a new file: `spec/chirp.yaml`, the as-built host chirp, the host's 250 us test chirp and the
   planning chirp: start, bandwidth, ramp, delay and waveform, each value with its source line in
   `spec/firmware/firmware_chirp_registers.csv`, `docs/firmware-asbuilt.md` or `spec/targets.yaml`, and the PFD
   cases, 40 MHz `main` and 20 MHz `special`. A value `spec/targets.yaml` calls a placeholder stays one. Inputs
   only: no derived result goes in this file.
2. CLK-02, `models/registers.py`: decode R0 to R7 of each chirp in `spec/firmware/firmware_chirp_registers.csv`
   against the ADF4158 sheet: PFD against its 32 MHz limit (N2), the cycle-slip bit and the conditions the
   sheet sets for it, the charge-pump code with RSET R1, steps, deviation and delay words; then the same words
   at 20 MHz. The words are what the code computes; no board was read back, and the rows say so.
3. [heavy] CLK-01, `models/loop.py`: open- and closed-loop transfer as fitted: charge pump (code and R1), C14,
   C10 with R4, the fast-lock path R2, U7 as the amplifier R5 and R6 set, with its own bandwidth and output
   range on 10V, R7 into VTUNE (C29 not fitted), and the VCO gain read from the HMC431LP4 tuning curve over 5.60
   to 5.90 GHz; phase margin and crossover at 40 and 20 MHz. Heavy because: the VCO gain changes across the
   band and comes off a curve, U7 sits inside the loop, and the margin has to be searched over the gain, the
   charge-pump tolerance and the part tolerances, not taken at one point. Check it by a second method (the
   closed-form third-order loop, or a step in time) in a test.
4. [heavy] CLK-03, `models/chirp.py`: tuning voltage over 5.60 to 5.90 GHz and over the as-built chirp from 5.20
   GHz (N1), against U7's output range and the HMC431LP4's band; ramp tracking error, settling after the ramp
   start, and the flyback against the ramp delay and the repetition rate, for each chirp of `spec/chirp.yaml`
   at both PFDs. Heavy because: the flyback is a large frequency step that can push the charge pump, U7 or the
   tune range out of their linear region, so a linear settling time holds only where the model shows it
   stays linear; say where it stops holding.
5. CLK-04 and CLK-07, `models/phase_noise.py` and `models/pll_spurs.py`: phase noise at the VCO output from Y2,
   U6, the ADF4158's normalised floor and 1/f figure, R4 and U7, and the HMC431LP4 free-running, each through
   its loop transfer; then the PFD, reference and integer-boundary spur positions over each chirp at both PFDs.
   The TG2520SMN sheet gives phase noise only for a 26 MHz unit: an assumption for the 40 MHz Y2, flagged.
6. CLK-05 and CLK-06, `models/tree.py`: level and edge at each load: Y2's clipped sine into U6, CLK0 through R13
   to the FPGA, CLK1 through R16 to U1 REFIN, CLK2 through R15 to U8 with R21, each against its input's levels
   and absolute maximum on the rail `power.yaml` gives (N4: the ADC clock pins against AVDD + 0.3 V). Then the
   jitter of Y2 and U6 against the ADC's signal-to-noise at 2 and 3 MHz (REQ-02).
7. CLK-08 and CLK-09, `models/reference.py`: Y2's tolerance after reflow, over temperature, supply and load, and its
   ageing, from the TG2520SMN sheet, as a range-scale error; then Y1 (12 MHz) with C208 and C209 at U33: load
   capacitance, start-up margin, drive level and tolerance against the ABM10 and FT2232H sheets. What the sheets do
   not give (the oscillator's transconductance, Y1's "-167" option) is flagged.
8. Publish `clocks.yaml`, each value with its case and validity range: clock frequencies (Y2, U6 outputs, the
   FPGA's 40 and 100 MHz and the ADC rate from `docs/firmware-asbuilt.md`, Y1 and the FT2232H's clocks); PFD rate per case; chirp timing
   per chirp (slope, ramp, delay, repetition, settling); the loop transfer, open, closed and from the tune
   line to the VCO output, with the VCO gain over the band; the intrinsic phase-noise spectrum; clock jitter at
   the ADC; PLL spur positions, with a level where the ADF4158 sheet gives one; and the probe levels (each clock output, VTUNE at both band edges, MUXOUT).
   A quantity a consumer needs and this domain cannot give is published as missing, not left out.
9. Rewrite the evidence of the four findings, R2, N1, N2 and N4, from the new results, and confirm, correct or
   close each. R2 and N2 stay open with a `next_step:`; the 40 MHz rows are expected to fail and go to the
   Depth Backlog. New findings take the `CK` prefix. Check every severity against its consequence.
10. Cards for every evaluation, with a circuit picture of the loop and the tree, the equation and the verdict,
    the 40 MHz main case first and 20 MHz beside it. Then run `./run uv run python tools/analyze.py clocks`, and
    look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a typical value, a worst case and its corner, and a limit with its datasheet page or requirement id.
- Every PLL row at 40 MHz has a 20 MHz row beside it marked special, and no row presents 20 MHz as the board as built.
- `spec/chirp.yaml` holds inputs only, each with its source line.
- Every register field judged comes from `spec/firmware/`, and the loop margin is checked by a second method in a test that does not call the model.
- `clocks.yaml` publishes each quantity `PLAN.md` Appendix A gives `clocks` for its four consumers, or marks it missing.
- The independent audit traces each number it samples to the netlist, a datasheet page, a firmware extract or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/clocks/audit.yaml`.

## Out of scope
- Choosing the PFD, loop-filter values or the ADC clock divider, and any firmware or host-script change: findings only.
- Supply ripple as jitter and reference spurs (`brd-06`), the receive floor from phase noise on the leakage (`brd-06`), spur levels (`brd-10`).
- Time-domain simulation of cycle slips and parameter studies (Step 5).

## Rules
- This directive changes only `analysis/clocks/`, `analysis/_shared/handover/clocks.yaml`, its findings in `spec/findings.yaml`, new files under `analysis/_shared/` and `spec/` (`spec/chirp.yaml`), and new entries in `datasheets/manifest.yaml`. No existing shared file is edited.
- No firmware or host-script file is edited, and none is proposed.

## Allowed commands
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/clocks/*`
- `./run uv run pytest *`
- `./run tools/fetch_sources.py *`
- `git grep *`
- `cat analysis/*`
- `cat docs/*`
- `cat spec/*`
- `cat runs/*`
- `head analysis/*`
- `head docs/*`
- `head spec/*`
- `head runs/*`
- `ls *`

## Log

### 2026-12-18
Commits:
- 97253de brd-08: clocks drafted in lane/brd-08
- ac1febe brd-08: CK1 to CK4 owned by CLK-09, CLK-03, CLK-08, CLK-02; CK2 and CK4 carry as_built; generated tables rewritten
Notes:
- brd-08 step 10 part B cardkit notes (cosmetic, tools/ not edited):
- PPTX scope slide: the system figure is centred on the slide, not in its right-hand box, so its white margin covers the right part of the in-scope text (clocks slide 2). The PDF shows it whole.
- PPTX "what was checked" slides: a card with two pictures (visual and visual2) stacks both small at the left with dead space between them and the equation panel; the "Rows:" line (up to 10 ids) wraps into the top of the first picture.
- PPTX result slides carry only the table, or only the rows lead for cards with up to three rows; the `changes:` and `next_step:` text appear in the PDF and on the "Flagged gaps" slides only. CLK-07's "no spur limit" is therefore also in the visual_note.
- PDF: a card often starts at the foot of a page and its figure moves to the next page, leaving half-empty pages (pages 6, 10, 12, 14, 19).
- A survey row's `note` starts with the model id (for example "loop.py asbuilt@main gm: ..."); as a row_lead it reads as a prefix in the "Flagged gaps" slides. Row notes belong to the models, so they were not rewritten.
- Overview slides: a group of more than 7 rows overflows the status text of its tiles (limit is 0.5 in per tile), so CLK-01 and CLK-03(b) were split into 40 MHz and 20 MHz groups.
Verify: pass: analyze --check --breadth-only --strict-numbers clocks PASSED (274 s, tree untouched); pytest 187 passed
Independent review: two independent read-only reviews (numbers; steps and report), round 2 recheck of every number, rating and source gap; recorded in analysis/clocks/audit.yaml (audit.py --check ok)
