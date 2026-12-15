# Audit rubric, 2026-12-12 (the user's request)

The user's concern, in their words: "how much the numbers are fluctuating with each review"; "in the
power analyses, make sure that we (where possible) performed spice models for all of the core
circuits and simulated/evaluated as much as we could (same with RF as well). Ideally, each analysis
should evaluate the board in its entirety first (and clearly report/explain that) and then do a deep
dive of specific concerns that come from that, not the other way around."

You audit ONE analysis folder of the 2-RX board (`kicad/`). Read-only for the repo: change no
tracked file, commit nothing, run no LTspice or long model runs (reading committed data in
`sim/`, `build/`, `data/` is enough; short python one-liners and `kicad-cli` netlist exports into
the scratchpad are fine). Write your full findings to the file named in your prompt (untracked,
under `reports/temp/audit_2026-12-12/`), using Write. Sources: the folder's `README.md`,
`writeup.md`, `review.yaml` or `figures.py`, `deck.yaml`, models, `sim/`/`build/` data, its tests,
the directive(s) in `docs/directives/` and their `## Log`, `docs/goals/analysis.md` (Rules),
`docs/requirements.md`, `docs/findings.md`, and `git log -- analysis/NN_name`.

## A. Whole-board coverage (the most important part)
1. From the schematic (export a netlist with `kicad-cli sch export netlist` into
   /tmp/claude-1000/s/052993908169/scratchpad/<your own subfolder>, or read `kicad/*.kicad_sch`), list EVERY circuit
   and active part that belongs to this analysis's subject (for power: every converter, regulator,
   rail, protection part and load; for sequencing: every enable, supervisor and rail; for RF: every
   part from the VCO to each antenna port and from each antenna port to the mixer outputs, both
   receive chains; for IF/ADC: every stage from the mixer outputs to the FPGA pins, both channels;
   for supply noise: every rail, regulator, bead and sensitive load).
2. For each, one table row: evaluated or not; by what method (LTspice or other circuit simulation /
   EM simulation / nodal or analytic model / datasheet equation / hand estimate / not at all);
   whether a second method cross-checks it; whether the report shows the result.
3. Name every core circuit that is NOT simulated although a simulation is feasible with the tools
   available (LTspice in the `fmcw3-sim` Docker image; openEMS where already used; vendor SPICE or
   S-parameter models that can be downloaded). TI's encrypted PSpice models cannot be run (not
   approved), so for TI parts say what LTspice-compatible or behavioural model would do instead.
   For each, say what the simulation would add and roughly how much work it is (small / medium /
   large).
4. Name anything on the board in this subject that the analysis never mentions.

## B. Order of the report
Does the writeup and the deck FIRST evaluate the whole board in this subject (a coverage table or
system slide where every block has a result and a status, with an explanation of what was
evaluated and how), and only THEN go deep on the concerns that evaluation raised? Or does it go
straight to chosen concerns? Quote slide titles/section headings in order as evidence. Say exactly
what would have to be added or reordered.

## C. Correctness and stability of the numbers
1. Reproduce by hand the 3 to 5 headline numbers (the ones a design decision hangs on) from the
   stated inputs. Report each: reproduces / does not / inputs not stated.
2. Inspect how every worst case is built. Known fault patterns found in today's reviews; look for
   each explicitly:
   - a typical-to-minimum spec gap given at DC applied at a frequency where it does not hold;
   - factors of one chain evaluated at different frequencies, temperatures or corners;
   - the worst case chosen in the wrong direction or wrong unit for the check (e.g. at the high gain
     when the check refers to the input), or a "worst" that is better than the typical;
   - the "worst with the local temperature" case copied from the plain worst case, not computed;
   - a bound from one component only when the netlist puts several on the node (or the reverse);
   - a dominant worst-case factor that appears in no corner table and no slide;
   - a stated uncertainty far smaller than the spread between typical and worst;
   - worst cases that stack independent extremes without saying so;
   - a result compared with a reference value but worded as a limit;
   - a number in prose/records that does not match the data files.
3. From `git log` and the directive Logs: how much did the headline numbers move between review
   rounds, and why each time (model error, input error, worst-case construction, wording)? What
   would have caught it before the review?
4. Second methods: is each headline number checked by an independent method (hand calculation in a
   test, simulation against analytic), or only by its own model?

## D. Output
Write the file with these sections: Summary (5 lines); A table and lists; B; C; then
"Recommended fixes" as a numbered list, each with severity (high: a headline conclusion may be
wrong or a core circuit is unevaluated; medium; low), what to do, and effort (small / medium /
large); then "What the next analyses should do differently" (rules that would have prevented the
faults you found). Plain language, short sentences, every number with its source file. Do not
soften: say plainly what is wrong and what is right.

Return to the controller only: the file path, the 5-line summary, and the high-severity fixes
(one line each).
