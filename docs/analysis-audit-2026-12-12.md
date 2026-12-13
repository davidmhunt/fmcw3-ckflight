# Audit of analyses 31 to 35, 2026-12-12

Record of the audit the user asked for on 2026-12-12: why the numbers move between reviews, whether
every core circuit was simulated, whether each analysis looks at the whole board first, and whether a
person can review the work. Six independent read-only audits ran against one rubric. Their full
reports are kept untracked in `reports/temp/audit_2026-12-12/` (`31_power.md`, `32_sequencing.md`,
`33_rf_chain.md`, `34_if_adc.md`, `35_supply_noise.md`, `organization.md`, `SUMMARY.md`). The rules
that follow from it are in `docs/goals/analysis.md` ("Survey first, then deep dives") and
`docs/analysis-review-checklist.md` section 0.

## What the audit found

1. **Why the numbers moved.** The typical numbers did not move and were reproduced by hand in all
   five analyses. The worst cases moved because they were stacked from separate offsets in code with
   no single corner table; the corner search maximised an intermediate quantity, not the effect
   judged; "by hand" tests called the model's own functions; and placeholder inputs carrying most of
   the spread were in no corner table.
2. **Simulation coverage.** Only the 12 V hot plug (31), the power tree transient (32), the coupler
   and passives (33), the small-signal IF chain (34) and the passive supply filters (35) were
   simulated. Every converter, regulator and active RF part was judged from datasheet numbers.
3. **Whole board first.** No analysis opened with a coverage table from the netlist; each went to its
   named paths. Parts and interfaces never examined are listed in the per-analysis reports.
4. **Reviewability.** Decks carry a methods group per evaluation and every circuit has a netlist and
   schematic pair with an agreement test. Against that: 31 and 32 did not rebuild at HEAD, 19 of 22
   LTspice schematics have no wires, there was no index of current and superseded analyses, and
   `tools/where.py` guesses.

## Results that may be wrong (highest first)

| # | Analysis | What | Possible error |
|---|---|---|---|
| 1 | 31 | Regulators U22 to U25 "Meets" on output capacitance; the stability plot excludes ceramic ESR | status should read "Not shown" |
| 2 | 31 | Bucks at 33 uH, 4 to 10 times the validated range, no loop model | stability unshown |
| 3 | 31 | Board rise 72 C on a fixed film coefficient of 10 W/m2K | rise may halve; 32 and 34 depend on it |
| 4 | 34 | Chirp-start leakage step passes the high-pass | isolation needed may be about 14 dB higher |
| 5 | 34 | Overdrive check used 3V3A for U8, which is on 3V0 | limit 0.3 V lower |
| 6 | 33 | TX typical 0.5 to 1.0 dB below the graph and S-parameter file | 24.4 dBm overstated |
| 7 | 33 | LO level with an open TX port through Z1's 5 dB directivity | +4 / -6 dB, not evaluated |
| 8 | 31 | 12 V ripple 217 mV and hot-plug 42 V are single-capacitor figures | about 43 mV and 31 V on the whole node |
| 9 | 32 | Finding P26 exists only at 145 to 155 C divider temperatures | ambient margin +17.8 mV |
| 10 | 35 | Gain-block and LNA supply modulation not evaluated | about 6 dB above the floor (estimate) |
| 11 | 31 | U25 headroom gap (-7 mV) missing from the summary and deck | reporting |

## How the fixes are made

For each analysis, in the order 31, 33, 32, 34, 35 (the user, 2026-12-12): the survey is done
completely first (`coverage.yaml`, every core circuit simulated or modelled behaviourally); what it
flags is then reconciled with the original findings and the audit above; what is left is fixed; an
independent reviewer checks the result against the rules. Commits carry `Directive: <id>-audit`.
ana-06 to ana-08 are paused until this is done.

## Record of fixes

| Analysis | What changed | Old value | New value | Cause | Commit |
|---|---|---|---|---|---|
