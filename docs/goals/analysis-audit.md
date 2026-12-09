# analysis-audit: Finished analyses brought up to the audit of 2026-12-08
Status: done
Base: friday/analysis
Land: pr

## Goal
The analyses that were finished before the audit of 2026-12-08
(`docs/analysis-audit-2026-12-08.md`) are corrected and brought to the audit rules of the
`analysis` goal and the amended deck standard, without holding up the run order of `analysis`.
It holds when each listed directive is done and its branch is merged into `friday/analysis`.

## Directives
1. ana-12: Power analysis corrected after the audit: thermal model, corners, rail voltages at
   the loads, and the deck

## Notes
- A goal of its own only so that `friday start` in the `analysis` clone is not held by a
  directive that runs in a second clone. The rules of `docs/goals/analysis.md` apply here in
  full (frozen schematics, limits before results, findings register, decks, Methods).
- The user, 2026-12-08: "run the rest of the analyses as well while incorporating the feedback
  from the audits ... whatever analyses are completed are high quality and meet the criteria".
- A matching directive for the sequencing analysis (ana-02, built before these rules) is written
  once ana-02 has landed, if its results need it.

## Rules
- The `## Rules` of `docs/goals/analysis.md` hold for every directive of this goal.
- A hook denies file reading and writing through Bash (`cat`, `head`, `sed`, heredocs, `cp`): use
  Read, Grep, Edit and Write, and put scripts in files.

## Log
- 2026-12-09: Landed: 1 directive(s) reverified on friday/analysis-audit; PR into friday/analysis.
