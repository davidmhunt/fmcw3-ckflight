# spec-01: Requirements and capabilities agreed with the user, the derived limits, and the findings register
Status: done
Goal: analysis
Node: any
Deliverable: doc
Accept: user
Verify: ./run uv run pytest tests/test_targets.py tests/test_limits.py tests/test_findings.py -q && ./run tools/build_report.py analysis/30_requirements --check
Hardware: none

## Goal
The radar's requirements and capabilities are agreed with the user and written down, every design
value of the target set is set by the user (none assumed), the limits the analyses test against
are derived from them in one file, and the findings of the 2026-12-03 review are in a register.
It holds when `docs/requirements.md` numbers every requirement with its source and the analysis
that verifies it, `analysis/targets/limits.yaml` loads and each limit recomputes from the
requirements, and `docs/findings.md` lists every seeded finding with the directive that answers it.

## Steps
1. Capability brief, before the session. `analysis/30_requirements/capability.py`, from the
   existing models (`analysis/17_rf_chain`, `analysis/11_board_1rx`, `analysis/16_adc_2rx`) and the
   firmware at a recorded commit: what the boards as designed can do and what trades against what.
   Beat frequency against range, chirp time and bandwidth; the usable range window from the IF
   response, the 400 kHz high-pass and the 2 MSPS output; range resolution; chirp repetition and
   unambiguous velocity; range against antenna gain and target size; the noise floor as built and
   with a band-limited decimation filter; the band and power against the 5.725-5.875 GHz ISM
   allocation (cited, not interpreted). The firmware's as-built configuration (chirp, sample rate,
   decimation, filter file, PLL registers) goes into `docs/firmware-asbuilt.md` with file, line and
   commit. Estimates from the review that no model backs yet (phase noise on the leakage) are
   shown as estimates.
2. Session with the user (interactive, in the main session; the user decides, the agent brings
   the numbers of step 1). One requirement at a time: the use and platform; minimum and maximum
   range and target size; range resolution and chirp bandwidth; chirp time and repetition rate;
   velocity; IF band and output sample rate; antennas (gain, spacing, expected isolation); TX
   power and band; the minimum and maximum operating ambient, the enclosure and airflow, and
   whether it must start cold; the 12 V input range; the mechanical envelope (the largest board
   size, and whether the mounting holes and connector positions are fixed); board quantity; what
   differs for the 1-RX board, and whether it stays a separate design now that sourced parts
   can be ordered through JLC (the user, 2026-12-03: the 2-RX is back on the LTC2292 and the
   1-RX baluns on the Johanson part, par-20 and rx1-07; the 1-RX keeps the AD9237 and the LT6231
   for now). Each value is recorded as `set` with the date, or as `open` with
   what settles it. Nothing is marked `set` without the user's answer.
3. Write the result: `analysis/targets/default.yaml` (the schema in `tools/targets.py` extended for
   the new keys, `tests/test_targets.py` updated), and `docs/requirements.md`: requirements
   numbered REQ-01 on, each with the value, why, which board, and the directive that verifies it;
   then the capabilities that follow from them (range window, resolution, update rate).
4. Derived limits: `analysis/targets/limits.yaml`, `tools/limits.py` (loader, as `tools/targets.py`)
   and `tests/test_limits.py`. Each limit has a formula from the requirements, a source and a
   hand-worked value in the test: receive noise floor and noise figure for the maximum range;
   in-band spur level; phase noise at the IF offsets for the stated leakage and delay; ripple at
   the VCO supply from the pushing figure; alias rejection ahead of the decimator; IF passband
   and ADC headroom; TX-to-RX isolation needed; junction temperature at the maximum ambient. A
   limit the user has not settled is listed as `open`, not guessed.
5. Findings register: `docs/findings.md`, seeded from the review (P1-P9, R1-R9, I1-I5): id, board,
   severity, what, evidence, the directive that answers it, options, status. P8, I4 and I2 are
   seeded as closed by the user's decision of 2026-12-03 to keep the LTC2292 on the 2-RX (par-20),
   with that decision as the evidence. `tests/test_findings.py` checks the format and that every
   open row names a directive of this goal or of `layout-review`.
6. Report and deck `analysis/30_requirements` (writeup, deck, runbook): the requirements, the
   capability charts of step 1 marked with the chosen values, the derived limits, the open items.
   `MANUAL.md` gains `tools/limits.py`; `STATUS.md` and `PLAN.md` record the requirements as set.

## Acceptance
- No value in the `design` group of `analysis/targets/default.yaml` has status `assumed`; each
  `set` value carries its date, and each `open` one says what settles it.
- Every requirement in `docs/requirements.md` has a number, a board, a reason and a verifying
  directive; the chirp in it agrees with `docs/firmware-asbuilt.md` or the difference is stated.
- Every limit in `limits.yaml` recomputes from the requirements in `tests/test_limits.py` by a
  hand-worked formula.
- Every finding of the review (23 ids) is a row of `docs/findings.md`, with an answering directive
  or, for the three closed by the LTC2292 decision, the decision that closed it.
- The capability charts rebuild for another target set with `--targets NAME`.

## Review
- Read `docs/requirements.md` against what you said in the session: every number is yours.
- Open `reports/30_requirements_ppt.pdf`: the capability slides and the derived-limits table.
- Skim `docs/findings.md`: the directive named for each finding.

## Out of scope
- Any change under `kicad/` or `kicad-1rx/`, and any firmware change.
- Choosing antennas or a regulatory position; they are recorded as the user states them.
- New models: the brief uses the existing ones and labels what they do not cover.

## Rules
- The requirements are the user's. The agent proposes with numbers and records; it does not set.

## Allowed commands
- `./run *`

## Log

### 2026-12-08
Commits:
- (none)
Notes:
#### spec-01 session notes (2026-12-08)

Working record of the requirements session; step 3 writes `docs/requirements.md` and
`analysis/targets/default.yaml` from it. Each item: the user's answer as given, then how it is
proposed to be recorded (set / open, pending the user's confirmation where marked).

#### Answers, 2026-12-08

1. **Use and platform**: drone-mounted SAR; targets of all kinds (people, vehicles, terrain and
   trees, corner reflectors). The user runs a separate link budget; this work is to design and
   characterise the board's FMCW performance so it can feed that link budget.
   - Record: REQ use = drone-mounted SAR (set). Range/target/antenna requirements are the
     user's link budget, not this spec: the spec instead delivers a **board parameter sheet**
     for the link budget (TX power, band, chirp limits, RX noise figure and noise floor, IF
     band and max beat, sample rate, phase noise / leakage-limited floor, dynamic range,
     compression points, power draw).
2. **Ambient**: mostly room temperature, commercial-grade parts acceptable; where possible
   support -40 to +85 C.
   - Proposed (confirm): required operating ambient = a room-temperature range (bounds to
     confirm); -40 to +85 C as a goal: ana-01's audit flags each part not rated for it, and
     analyses report the hot and cold ends of both ranges. No cold-start requirement (confirm).
3. **12 V input**: fed by the user's own regulator board. Need the board's voltage and current
   limits. Design goal about 12 V, 3 A; tell the user if over 5 A.
   - Record: input nominal 12 V (set); current budget goal <= 3 A, report if > 5 A (set).
     Input voltage tolerance: open (ask).
4. **Size**: 10-20 mm extra available as needed; prefer the RF chain not to move, other parts
   may; the housing is designed around the board.
   - Record: growth up to 20 mm (set); RF chain placement kept (set). Which dimension(s): ask
     (the 2026-12-03 plan said height, SMA edge and USB-C/jack edge kept).
5. **Quantity**: 3 of each board (set).
6. **1-RX**: removed for now; focus on the 2-RX. The 1-RX stays available if something is
   needed immediately; left as is.
   - Record: 2-RX is the only board going forward (set 2026-12-08). Analyses, layout-review,
     changes and build cover the 2-RX only; `kicad-1rx/` frozen as is. Open: whether rx1-07
     (already approved) still runs, and whether par-21 still reports the 1-RX.

#### Answers, 2026-12-08 (second round)

- **Board parameter sheet** confirmed as the deliverable for the user's link budget: TX power
  and band; chirp limits; RX noise figure and noise floor; IF band and largest beat frequency;
  sample rate; phase noise and the leakage-set noise floor; dynamic range and compression
  points; power draw.
- **Ambient**: required 0 to +70 C (set); goal -40 to +85 C (set): parts audit flags parts not
  rated for it, analyses report both. Cold start below 0 C: not required (inferred from the
  required range; confirm only if it matters).
- **12 V input**: 12 V +/-5 % (11.4-12.6 V) at the board (set). Context, not in the spec: the
  regulator board runs from a 6S pack, 21-24 V per the user (25.2 V at full charge). Check
  whether +/-5 % is reasonable for that: told the user yes (a buck from 21-25 V holds 1-2 %
  static; 5 % leaves room for load steps and cable drop at 3 A); its input must take 25.2 V.
- **Growth**: height on both edges, width on the side away from the SMAs; RF chain stays (set).
- **1-RX**: shelved 2026-12-08; rx1-07, rx1-06, rx1-04 moved to the blocked goal `rx1-shelved`
  (commit 5f0cbfb on friday/parts); par-21 narrowed to the 2-RX. Analyses cover the 2-RX only.

#### Questions pending
- (none from the first block; chirp, IF and range questions wait for the capability brief)

#### Notes
- PSpice for TI not available (the user, 2026-12-08).
Verify: not run
Independent review: not recorded
Blocked: Not implemented: tests/test_limits.py and tests/test_findings.py do not exist. Session was about the status line; waiting on the user to decide whether to run /friday:execute spec-01.

### 2026-12-08
Unblocked: was blocked: Not implemented: tests/test_limits.py and tests/test_findings.py do not exist. Session was about the status line; waiting on the user to decide whether to run /friday:execute spec-01.

### 2026-12-08
Commits:
- f5fb686 spec-01: unblock
- a4f50a0 spec-01 step 6: requirements deck and report rebuilt in the style of the final parts deck
- 1ad7292 spec-01 step 6: STATUS.md and PLAN.md record the requirements as set, the 1-RX shelved and the parts directives dispatched (2026-12-08)
- 73f1ee6 spec-01 step 6: MANUAL.md covers tools/limits.py, capability.py, render_findings.py and the 30_requirements runbook
- adcf334 spec-01 step 6: report and deck analysis/30_requirements (23 slides), runbook, 30_requirements row of the runbook index
- 36ef4cc spec-01 step 6 (A): the user's confirmations of 2026-12-08: growth 10-20 mm per edge, IF flatness and alias allowance set, stretch rate 8 MSPS / 32 MB/s
- 16eea91 spec-01 step 5: docs/findings.md rendered from analysis/30_requirements/findings_register.yaml
- 534ec94 spec-01 step 6 (part): capability charts rerun for the final target set and marked with the REQ-03/04/05/09 values; IF-max trade table and chart
- f3f426f spec-01 step 5: findings register data (30 rows), its renderer and tests, and the board parameter sheet (28 provisional rows)
- 290103f spec-01 step 4: limits.yaml, tools/limits.py and tests/test_limits.py (17 derived, 2 proposed, 8 open)
- d6a9ce5 spec-01 step 3: target set from the session of 2026-12-08, and docs/requirements.md (REQ-01 to REQ-12)
- ad167bf plan: ana-02 sizes the 1-RX sequencing fixes (F3a, F4e, 3V0 enable order) for the 2-RX LTC2292 for the first change list (the user, 2026-12-08)
- abb0411 Merge branch 'friday/parts' into friday/analysis
- f9f6565 par-16: accepted
- 8d5e352 par-17: accepted
- 806c2f7 spec-01 step 1: capability brief, firmware as-built, brief for the requirements session
- ba1974b spec-01: blocked
- 5f0cbfb plan: shelve the 1-RX (the user, 2026-12-08): rx1-07, rx1-06, rx1-04 to the blocked goal rx1-shelved; par-21 narrowed to the 2-RX; build grows in height and on the non-SMA side
- 8ec6940 Merge branch 'friday/parts' into friday/analysis
- fb810bb plan: approve par-20, rx1-07 and par-21 (the user, 2026-12-08); par-21 takes what is bought from the user's JLC library export of 2026-12-08
- 6e2d8aa Merge branch 'friday/parts' into friday/analysis
- c89524e STATUS, PLAN, README, MANUAL, parts records: sourcing rule, 2-RX back to the LTC2292, purchase list, regrouped goals (the user, 2026-12-03)
- d9d4097 plan: parts ends at the schematic baseline and the sourcing report; par-20, rx1-07, par-21 proposed; goal build holds the layout and order directives
- 52020d7 plan: goal analysis (spec-01, ana-01 .. ana-09), approved by the user 2026-12-03; replaces sim-spurs
- 6c4ad28 Merge branch 'friday/parts' into friday/analysis
- 225abdf STATUS, PLAN: plan revised 2026-12-03 (the user): requirements first, analyses on the frozen schematics for both boards, then iterative change passes; analysis goal replaces sim-spurs
- ccd54ec STATUS, PLAN: design and plan review of 2026-12-03 pending; correct the 20 MHz PFD loop-filter statement (stable as fitted)
- 533ad64 STATUS, PLAN: ADF4158 PFD 20 MHz by R = 1 with RDIV2 (the user, 2026-12-03); sim-spurs refresh draft in reports/temp
- 6516288 STATUS: ADF4158 PFD options; the reference doubler is ruled out at a 40 MHz REFIN
- d2cfaff STATUS: overnight 2026-12-03 (par-19 blocked, rf-01 and rf-02 awaiting review, PFD decision, sim-spurs refresh pending)
Notes:
#### spec-01 session notes (2026-12-08)

Working record of the requirements session; step 3 writes `docs/requirements.md` and
`analysis/targets/default.yaml` from it. Each item: the user's answer as given, then how it is
proposed to be recorded (set / open, pending the user's confirmation where marked).

#### Answers, 2026-12-08

1. **Use and platform**: drone-mounted SAR; targets of all kinds (people, vehicles, terrain and
   trees, corner reflectors). The user runs a separate link budget; this work is to design and
   characterise the board's FMCW performance so it can feed that link budget.
   - Record: REQ use = drone-mounted SAR (set). Range/target/antenna requirements are the
     user's link budget, not this spec: the spec instead delivers a **board parameter sheet**
     for the link budget (TX power, band, chirp limits, RX noise figure and noise floor, IF
     band and max beat, sample rate, phase noise / leakage-limited floor, dynamic range,
     compression points, power draw).
2. **Ambient**: mostly room temperature, commercial-grade parts acceptable; where possible
   support -40 to +85 C.
   - Proposed (confirm): required operating ambient = a room-temperature range (bounds to
     confirm); -40 to +85 C as a goal: ana-01's audit flags each part not rated for it, and
     analyses report the hot and cold ends of both ranges. No cold-start requirement (confirm).
3. **12 V input**: fed by the user's own regulator board. Need the board's voltage and current
   limits. Design goal about 12 V, 3 A; tell the user if over 5 A.
   - Record: input nominal 12 V (set); current budget goal <= 3 A, report if > 5 A (set).
     Input voltage tolerance: open (ask).
4. **Size**: 10-20 mm extra available as needed; prefer the RF chain not to move, other parts
   may; the housing is designed around the board.
   - Record: growth up to 20 mm (set); RF chain placement kept (set). Which dimension(s): ask
     (the 2026-12-03 plan said height, SMA edge and USB-C/jack edge kept).
5. **Quantity**: 3 of each board (set).
6. **1-RX**: removed for now; focus on the 2-RX. The 1-RX stays available if something is
   needed immediately; left as is.
   - Record: 2-RX is the only board going forward (set 2026-12-08). Analyses, layout-review,
     changes and build cover the 2-RX only; `kicad-1rx/` frozen as is. Open: whether rx1-07
     (already approved) still runs, and whether par-21 still reports the 1-RX.

#### Answers, 2026-12-08 (second round)

- **Board parameter sheet** confirmed as the deliverable for the user's link budget: TX power
  and band; chirp limits; RX noise figure and noise floor; IF band and largest beat frequency;
  sample rate; phase noise and the leakage-set noise floor; dynamic range and compression
  points; power draw.
- **Ambient**: required 0 to +70 C (set); goal -40 to +85 C (set): parts audit flags parts not
  rated for it, analyses report both. Cold start below 0 C: not required (inferred from the
  required range; confirm only if it matters).
- **12 V input**: 12 V +/-5 % (11.4-12.6 V) at the board (set). Context, not in the spec: the
  regulator board runs from a 6S pack, 21-24 V per the user (25.2 V at full charge). Check
  whether +/-5 % is reasonable for that: told the user yes (a buck from 21-25 V holds 1-2 %
  static; 5 % leaves room for load steps and cable drop at 3 A); its input must take 25.2 V.
- **Growth**: height on both edges, width on the side away from the SMAs; RF chain stays (set).
- **1-RX**: shelved 2026-12-08; rx1-07, rx1-06, rx1-04 moved to the blocked goal `rx1-shelved`
  (commit 5f0cbfb on friday/parts); par-21 narrowed to the 2-RX. Analyses cover the 2-RX only.

#### 1-RX fixes to bring to the 2-RX (the user, 2026-12-08)

The user: keep the 1-RX power-sequencing fixes and carry them, and any other fixes like them,
to the 2-RX; shelve the rest of the 1-RX. From `docs/board-changes.md`:
- F1c U50 (1V0 supervisor) and F1d U51 (1V8 supervisor): already on the 2-RX (par-12). Nothing
  to do.
- F3a CLK divider (R15 68 ohm + shunt): on the 2-RX via par-16 (R15/R315, AD9238); par-20's
  restore removes it.
- F4e BAT54C clamps to 3V0: on the 2-RX via par-16 (D8-D12, sized for AD9238 pins); par-20
  removes them.
- U24/U23 enables from 3V0 (rail order, row 50): 1-RX only (rx1-03); never on the 2-RX.
- Everything else 1-RX-only is AD9237-specific (straps, VCMB, refs, PDWN R) or a part choice
  the 2-RX already shares; declined fixes (F1b, F2a, F2b, F2d, F4a, F5a, 3.3 V AVDD) stay declined.

Decided by the user 2026-12-08 ("go with your recommendation"); ana-02 step 6 added (ad167bf).
Plan: par-20 runs as the clean revert; these three become
findings in `docs/findings.md` with the user's intent "port to the 2-RX", answered by ana-02
(sequencing) against the LTC2292's pin limits, sized there and applied in the first change
pass, before any layout. Amend ana-02's steps to say so (after the step-1 agent finishes, to
avoid committing under it).

#### Answers, 2026-12-08 (third round, after the capability brief)

- **Band**: 5.60-5.90 GHz, 300 MHz, is the requirement (set, reconfirmed). Resolution 0.5 m
  follows.
- **Range**: the user targets 2 km maximum at about 0.5 m resolution, but does NOT want range
  specified: spec the minimum and maximum IF frequency instead, so the chirp stays the user's
  to design. (Record 2 km / 0.5 m as the use case behind the IF limits, not as requirements.)
- **Speed**: flexible; assume 15 m/s maximum for now (set as a planning value).
- **Decimation filter**: band-limited decimation filter is a firmware requirement (set), to
  `docs/firmware-requirements.md`.
- The user will design the chirp; wants the radar's capabilities to stay flexible.

Trade shown to the user (2 km, 300 MHz, 10 us gap, lambda 52.2 mm, PRF >= Doppler bandwidth
4 v sin(theta/2) / lambda): IF max 1 MHz -> T >= 4 ms, PRF 249 Hz, beam <= 25 deg; 2 MHz -> 2 ms,
498 Hz, 51 deg, 5 MSPS/ch (2.5x), 20 MB/s; 3 MHz -> 1.33 ms, 744 Hz, 81 deg, 7.5 MSPS, 30 MB/s;
5 MHz -> 0.8 ms, any beam, 12.5 MSPS, 50 MB/s. As built: analog -3 dB 879 kHz, 2 MSPS, data
path 8.89 MB/s.

- **IF band** (set 2026-12-08): f_IF,max 2 MHz required, 3 MHz stretch; f_IF,min <= 20 kHz at
  the board (the firmware high-pass sets the working cut). Derived: >= 5 MSPS per channel
  (2.5x), >= 20 MB/s to the host for both channels (7.5 MSPS / 30 MB/s for the stretch);
  flatness proposed +/-1 dB over the band (confirm in the write-up). ana-04 and ana-07 report
  what each limit takes (analog IF values, decimation, the FT2232H stream).
- Antenna azimuth beamwidth: not given; open (the user's link budget). The IF table shows which
  beamwidth each IF limit supports at 2 km, 15 m/s.

- **TX power** (set 2026-12-08): 24.4 dBm at the TX SMA (lowered from 25 dBm to ease the
  requirement; rf-01 typical 24.43 dBm). ana-03 verifies it at the temperature ends.
- **TX-to-RX isolation**: not a requirement. Reported capability on the board parameter sheet:
  the lowest isolation the receiver tolerates (compression criterion stated) and the noise floor
  against isolation (thermal and leakage-phase-noise limited), for the user's antenna design.
  `tx_rx_isolation_db` leaves the design group (or becomes a reported value).

#### Board parameter sheet (the deliverable for the user's link budget)
Rows: TX power and band; chirp limits (bandwidth, ramp time range, repetition rate, PFD,
settling); RX noise figure and noise floor (per IF frequency, as built and with the band-limited
filter); IF band and largest beat frequency; sample rate; phase noise and the leakage-set floor
vs isolation; lowest tolerable isolation; dynamic range and compression points (input P1dB,
ADC full scale referred to the antenna port); power draw (12 V current, typical and peak). Each
at 0 and 70 C (and -40 / 85 C goal ends where the models reach), with the directive that
verifies it; spec-01 seeds it with provisional values from the brief and rf-01, marked so.

#### Confirmations, 2026-12-08 (after the write-up agent's report)
- Board growth: 10-20 mm **per edge** (top, bottom, and the non-SMA side). Mounting holes and
  connector positions: not fixed (the housing is designed around the board, the user's first
  answer); the RF chain stays.
- Proposed limits accepted (set): IF flatness +/-1 dB over 20 kHz-2 MHz; alias allowance 0.5 dB.
- Stretch sample rate: 8 MSPS (40 MHz / 5, integer decimation) replaces 7.5 MSPS; stream
  32 MB/s for both channels at 2 bytes.
- docs/findings.md rendered and committed (16eea91) with the user's approval.

#### Questions pending
- none.

#### Notes
- PSpice for TI not available (the user, 2026-12-08).
Verify: pass 2026-12-08: test_targets, test_limits, test_findings passed; build_report analysis/30_requirements --check ok (24 slides). Full suite: 3 failures outside spec-01 (test_final_parts and test_par13_deck, fixed by par-21; test_runbooks_report::test_every_analysis_folder_is_indexed_once, par-19's test asserts no analysis folder above 22).
Independent review: friday:verifier 2026-12-08: PASS on all 5 Acceptance bullets; every requirement value backed by the user's session answers (runs/spec-01/notes.md); no weakened tests. Minor: R7 points at lay-04 (planned in layout-review, not yet written); a --targets build of another set rewrites the tracked deck sources. Deck rebuilt after the review in the 13_parts_final design-review style at the user's request (a4f50a0). The 13:39 blocked record came from another session, not this work; unblocked f5fb686.

Accepted by user: 2026-12-08
