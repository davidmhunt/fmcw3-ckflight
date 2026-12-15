# Cardkit: items 1–8, plan and progress

Controller: the fmcw3_work session (Fable). Approved by the user 2026-12-13 about 11:45: do items 1–8 with subagents,
stop after item 8 (no analysis migration yet). The user will have agy audit the final implementation.

## Ground rules
- The prototype in `reports/temp/format_trial/` is left as it is (untracked, the user's). Work happens on a promoted copy:
  `tools/cardkit/` (tracked, branch `friday/analysis`), CLI `tools/render_cards.py`, example manifests in
  `tools/cardkit/examples/NN_name/cards.yaml` (slices of 31, 32, 33; used as test fixtures).
- The old flow (`review.yaml`, `figures.py`, `deck.yaml`, `writeup.md`, `tools/deckkit.py`, `tools/build_report.py`) is not
  changed or removed in items 1–8. Analyses 31–35 are not migrated until the user says so.
- One agent at a time; sonnet for the build work, one opus check at the end. Agents commit with explicit paths and the
  trailer `Directive: cardkit`; the controller pushes.
- Typed-number rule: a warning for now; it becomes an error after 32 is migrated (the user's decision to confirm).

## Items
| # | Item | Stage | State |
|---|---|---|---|
| 0 | Promote `cardkit/` to `tools/cardkit/`, `tools/render_cards.py`, examples, MANUAL.md | A | done |
| 1 | Typed numbers: expression templates (`{row: a.worst - b.limit:.1f}`, ranges), `literal:` list per card, `--check` rule (warning) | A | done |
| 2 | Decisions and proposed changes from `analysis/30_requirements/findings_register.yaml` (optional fields change, effect, cost, owner, gate; manifest lists finding ids) | A | done |
| 3 | Built-in charts: `waveform` (from `.raw`), `bars` (rows against limit), `bode`; other charts stay `type: image` from a slim `plots.py` | B | done |
| 4 | Freshness: `--check` calls `tools/freshness.py` and the `.raw`/`.cir` hash check; figure older than its data fails | C | done |
| 5 | PDF with xelatex (keeps Ω, µ, ±); a failed PDF build exits non-zero; DESIGN.md says the PDF is required | C | done |
| 6 | Cut-off text: titles fall back to `short:`, captions wrap; remaining overflow is a `--check` error | C | done |
| 7 | Circuit colouring from data (board netlist refdes = board part; sources default to assumed); "assumptions none" with an assumed source fails | C | done |
| 8 | `tests/test_cardkit.py`; docs (`MANUAL.md`, `docs/design-review-decks.md`, DESIGN.md moved to `docs/cardkit.md`) | C | done |
| 9 | Independent check (opus) of items 0–8 against this list | D | done: not ready; findings F1–F8 |
| 10 | Fixes from the independent check (F1–F8) | E | running |

## Log
- 2026-12-13 11:50 plan written; stage A starting.
- 2026-12-13 item 0 done (d21881c): tools/cardkit/ + tools/render_cards.py, examples, MANUAL.md, reports/cards/ gitignored; 31's seven stage-B charts left as comments.
- 2026-12-13 item 1 done (d21881c, 41ebaf7): {expr:} + typed-number rule (warnings, --strict-numbers); 31/32/33 examples 111/87/45 -> 0 warnings.
- 2026-12-13 item 2 done (3224174, 41ebaf7): register fields decision/proposed_change (+see), decisions:/proposed_changes: list finding ids; tests/test_cardkit.py (26).
- 2026-12-13 item 3 done (9e5128d, d5acf5d): tools/cardkit/charts.py (waveform, bars, bode, xy; xy added); nine 31 charts + 32 fpga_ramps + 33 tx_power/lo_drive on result.chart; raw hash check; MANUAL.md reference; 39 cardkit tests.
- 2026-12-13 items 4-8 done (stage C): checks.py (freshness, raw/cir, figure age), cli.py (xelatex PDF via container pandoc + native xelatex, non-zero exit on PDF/layout failure), render_pptx.py (CardDeck titles, sentence fitting, wide-chart layout, no ellipsis), visuals.py + board.py (roles from the board netlist), literal warnings + `names:`, docs/cardkit.md, MANUAL.md, Dockerfile texlive-xetex (image not rebuilt).
- 2026-12-13 item 9 done: independent check verdict 'not ready yet'. F1 literal substring hole, F2 expr 9**9**9 stall, F3 freshness records of 31/33 do not cover survey data, F4 verdict text vs status (Decision needed, dBm margins, zero-limit rule), F5 33 example prose/table from old model, F6 cut-off/overlap leftovers, F7 typed-number misses (LaTeX, units, unscanned fields), F8 abs paths/--check writes/legend colour. Fresh clone cannot render: build/facts.json, build/*.png, .raw, untracked PPTX template. Stage E (fix agent) started.
- 2026-12-13 item 10 F1/F2: literal and names match whole tokens; {expr:} capped (no 9**9**9); 32 got "-0.3 V" declared, 33 tx_power got "1 dB".
- 2026-12-13 item 10 F3: --check lists data files read vs freshness.yaml (--strict-freshness), dates build/facts.json and tables; 33 freshness extended (survey_cascade), 31 left unchanged (survey.py --check says sim/survey.json differs).
- 2026-12-13 item 10 F4-F6: verdict text from coverage rules (dB margins, zero limit, Decision needed), 33 table and R16 text from the survey cascade, row formats/defaults, short: required, limits one format, legend/badge/verdict-slide layout.
- 2026-12-13 item 10 F7/F8 + extras: all strings scanned, more units/forms; Assumptions-none check; relative md links; --check in temp dir; final status lines; fixture tests/fixtures/cardkit/fx and tests/test_cardkit_fixes.py.
- 2026-12-13 controller close-out: all stages A–E committed and pushed (HEAD aa212a2). Strict check passes on 31/32/33 examples; full suite 1847 passed, 20 skipped (runbooks excluded; the 4 runbook failures are the known pre-existing ones). STOPPED here for the user's audit (agy).

## Open at stop (for the user)
- 31: `analysis/31_power/survey.py --check` reports sim/survey.json differs from the script (caps_1v0/3v8/5v6 fields: worst_unsettled_amplitude_mv vs worst_sim_mv). Predates cardkit (analysis 31 untouched by it). Needs `survey.py` rerun (no LTspice), then add survey.json, survey_ltspice.json, survey_fit.json, buck_loop.json, hotplug_ltspice.json to 31's freshness.yaml and rewrite the record. Until then the 31 example gives 5 "not covered by freshness" warnings.
- Docker image not rebuilt: `docker build -t fmcw3-tools docker/` adds xelatex; until then full renders need `./run --native`.
- `reports/templates/CPSL@Duke_Template.pptx` is untracked; a fresh clone cannot build decks. Track it or not: the user's call.
- Examples still depend on old-flow build files (build/facts.json, build/*.png, 32's build/checks.csv); migration must replace them before figures.py can go.
- 31 charts weaker than the prototype for lack of exported data: LD39200 capacitance-vs-ESR points, on-time continuous curve.
- Typed-number rule default is warning; `--strict-numbers` makes it an error (decide when to flip).

## After item 8 (not started, needs the user's go)
- Migrate 32 first, then 31, 33, 34, 35 (cards.yaml for the full coverage, tests re-pointed, old deck sources removed).
- Fold in the leftovers: 35 wording gaps (tune-line range and inductance source), the four unverified 31/32 review items.
- Then ana-06..08 written cards-first (add the PLL hand-off note to `docs/directives/ana-06.md` first).

## Round 2 (2026-12-13 evening): user go for AGY audit fixes + steps 1 and 2

User: "antigravity left a new md file from its audit. Go ahead and address those issues as well as
steps 1&2. I'll check back in tomorrow morning". Audit file: `AGY_AUDIT.md` (this directory).
Stop after 32 is migrated; do not migrate 31/33/34/35 and do not start ana-06..08.

| # | Item | State |
|---|------|-------|
| R1 | AGY H1-H7 (bugs) + tests for them | done (4bb4fbe, 3973797, 1aca15e): 181 cardkit tests pass |
| R2 | AGY M1-M3 (UX, fragility) + remaining section-3 tests | done (af268ee, 63ceef6, 2795635, b060424); board.py lib_symbols claim was not a bug |
| R3 | 31 `survey.py` rerun, five sim JSON files into 31 `freshness.yaml` | done (7366d3b): 31 strict check clean, no freshness warnings |
| R4 | Migrate 32_sequencing to a full-coverage `cards.yaml` (step 2) | manifest done (ea07bd0, 2224ad9): 48 cards, 53 rows, strict check clean; old deck sources NOT yet removed, tests not re-pointed |
| R5 | Independent check of the migrated 32 (opus), fixes | running |

AGY section 4 (build_report/build_all/new_analysis wiring, other migrations, Docker rebuild,
template tracking) is not in this round, except what 32's migration needs.

### Round 2 extension (user, 2026-12-13 evening: "good to continue with steps 3-5 now if you have the time")

| # | Item | State |
|---|------|-------|
| R6 | ana-06 carried-in notes (step 5) | done (e08701c); the cards-first change to ana-06's Verify/Acceptance is NOT made: plan amendment for the user |
| R7 | Migrate 31_power (incl. the two chart data exports, step 4) | pending, after R5 fixes |
| R8 | Migrate 33_rf_chain | pending |
| R9 | Migrate 34_if_adc | pending |
| R10 | Migrate 35_supply_noise (fold in the 35 wording gaps) | pending |
| R11 | Old-flow removal + tests re-pointed + build_report/build_all wiring | NOT started: do after the user has audited 32 |

Also: f2fa034 (35 freshness record follows 31's survey.json). Full suite after R1-R3: 1893 passed, 1 failed (that 35
freshness record, fixed in f2fa034), 20 skipped, runbooks excluded.

R5 result (opus, read-only): migrated 32 "not ready": N1 sequence.csv is 1-RX content; N2 percent x100 in 7 notes;
N3 u23 slow corner on the excluded board; N4 charts not the worst case, one `check:` key only; N5 U51 tree value
1.7318 V vs hand 1.7432 V not reconciled; N6 u50 limit 0.8653 should be 0.8739 (VHYS 2.5 %); N7 corner text vs data
(rail_12v, i_cp_tune); N8 usb_parts points at an LTC2292 figure; N9 conclusions miss 5 Gaps; N10 .asc strips unreadable,
partial crops; N11 C97 option on a different case set. Lost evidence wanted back: system pictures, corner table,
anchor/validity table, limits-used table, earlier-numbers table, decision option slides, risks table, bottom line.
Slides viewed by the checker: scratchpad check32/.
Fix plan: R5a (opus) data/survey fixes N1,N3,N5-N8,N11 + worst-case traces -> R5b (sonnet) card fixes N2,N4,N9,N10,
lost evidence, legibility, test skip. Then R7-R10 with these lessons in each brief.

User, 2026-12-13 ~17:10: "let's have you finish at the 32 report for now". R7-R10 (31, 33, 34, 35 migrations) are
ON HOLD until the user has seen 32. Finish R5a, R5b, re-render 32, then stop.
R5a done (f20a554, 28b1001, bee49bc, 4fcdfb0): A1-A7 fixed, no status changed; u50 limit 0.8739 V, margin 0.104 V; new sim/survey_traces.json (worst+typ traces with measurements), sim/survey.json#orders; tools/coverage.py accepts {data:} corner. R5b (cards) running.

User, 2026-12-13 evening (after viewing 32): "much more in alignment with what i was looking for. Go ahead and migrate
31-33 tonight ... once you get through 33, can you do a clean up of the repo though to remove things that are no longer
being used (e.g. lots of the other miscellaneous reports outside of the parts/analyses reports)".
Order now: R5b (32 cards) -> R7 31 (migrate, opus check, fixes) -> R8 33 (same) -> R12 repo clean-up. 34/35 stay on hold.
Clean-up rule: tracked files removed with git rm in one commit per group (recoverable); untracked files are moved to
an archive folder or listed for the user, not deleted; memory note "analysis-cleanup-pending" asks for a keep/archive
list first.
R5b done (9f87c6d..1b9c6bc): 32 = 51 cards, 127 slides, strict check clean. Left: U8/U30 sheet crops tiny, wide adc_*_dd asc strips small, P24 decision text not extended, limits_table shows raw keys. R7 (31) started.
R7 31 manifest done (750e473, 055aa73, eef1090): 46 cards (9 deep dives), 89 rows, 122 slides, strict clean. Opus check running.
R7 check (opus): 31 "not ready", N1-N13: N1 hotplug bracket claim false at worst lead; N2 175 C is the model clamp
(PA real 281 C at floor) shown as a value, raw paths in coverage out_of_range; N3 corner labels pin_u8/u50/u51,
u17_feedback; N4 u17_feedback start-up not stacked on DC worst (maybe Gap); N5 register P2/P4/P1/P13 text vs old deck,
P11 options wrong; N6 headroom typical bars mix cases; N7 Fig 20 axis is nominal C; N8 rule artefacts (percent of band
width; rail_3v8 limit not the tightest load; 70 ns is typical); N9 hotplug caption cap list, power_budget 5V6 DC max;
N10 lost: reverse polarity, hot-plug waveforms, bulk-cap option, regulator load vs rating, rail-load table, risks table,
flagged-lines visual2 missing in pptx; N11 rows without own chart; N12 legibility; N13 test/crops details.
Plan: R7a (opus) data/register side -> R7b (sonnet) cards + four small kit fixes (bars log axis, formula panel scale,
zero-line label, table visual2 on pptx).

User, 2026-12-13 night: finish the 31 rework (R7a data, R7b cards), then STOP. 33 migration and the solo clean-up are
cancelled. Next, with the user: (1) repo clean-up toward the final organisation, done together; (2) a "reset" of the
analysis approach: prototype -> breadth (survey goal: complete organised picture, flags only) -> depth (separate goal
probing the flagged areas).
31 rework reduced (user agreed): finish R7a data fixes; R7b = truth-only card pass (N1, N2 labels, N6, N9, changed keys). DROPPED for the reset: N10 missing evidence cards, N11 rows without own chart, N12 legibility, the four kit defects (bars log axis, formula panel scale, zero-line label, table visual2 on pptx), N13 test/crops details.

## STOPPED 2026-12-13 night (user: "let's drop 31 ... use 31 as an initial prototype moving forward")

- R7a data-fix agent stopped before its checks finished. Its uncommitted, UNVERIFIED work (B1-B8: survey.py,
  thermal/regulators/loads/input12v models and data, coverage.yaml, register, tests) is saved as stash@{0} and as the
  local branch `wip/31-data-fixes-unverified` (not pushed); the working tree is back at HEAD f6615b2.
- 31 on the branch: `cards.yaml` (46 cards, 89 rows, strict check passes) with the check's findings N1-N13 NOT fixed.
  `reports/cards/31_power/` is that rejected version. The N1-N13 list above is the input for the 31 prototype.
- 32: done, accepted by the user as the style reference (`reports/cards/32_sequencing/`).
- 33, 34, 35: old flow, not migrated. Old report sources of 31/32 not removed.
- No agents or background jobs of mine are running.
- Next (with the user, morning of 2026-12-14): clean-up and reorganisation proposal, then prototype on 31
  (PLAN.md "Reset of the analysis approach").
