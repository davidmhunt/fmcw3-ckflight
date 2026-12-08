# spec-01: Requirements and capabilities agreed with the user, the derived limits, and the findings register
Status: approved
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
