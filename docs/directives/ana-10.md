# ana-10: Methods slides for the power deck: one group per evaluation, with the parts, the model, the results and how to run it
Status: done
Goal: analysis
Node: any
Deliverable: slides
Accept: auto
Land: pr
Verify: ./run uv run pytest tests/test_deck_standard.py tests/test_power.py tests/test_temperature_audit.py -q && ./run tools/build_report.py analysis/31_power --check
Hardware: none

## Goal
The power deck (`analysis/31_power`, built by ana-01) explains how each of its evaluations was
done, in the manner of deck 13's slide per part (the user, 2026-12-08: "a slide (or multiple) for
each evaluation that was performed describing what was done, what components were included in
that analysis (a picture would be helpful) a diagram of the simulation if one was conducted, and
the results from the simulations ... Also, how to run that simulation and view the results"). It
holds when the deck has a Methods section, after Risks and actions and before Backup, with one
group of slides per evaluation as `docs/design-review-decks.md` item 7 says, and
`tests/test_deck_standard.py` passes on it.

## Steps
1. Shared picture helpers in `tools/`, so every analysis deck can use them:
   - a schematic crop with chosen references highlighted, moved or imported from
     `analysis/13_parts_final/sch_geom.py` (headless: `kicad-cli sch export pdf` and Ghostscript),
     not written again; deck 13 keeps working (its tests pass);
   - a board picture with chosen references highlighted, from `analysis/13_parts_final/board_geom.py`
     in the same way;
   - a circuit diagram drawn from a committed SPICE netlist or `.asc`, each part labelled with its
     value and the KiCad refdes it stands for, with a test that every netlist element is in the
     picture. A tool a later analysis uses goes in `MANUAL.md`.
2. One group of slides per evaluation of ana-01, each slide tagged "Method N" (summary layout
   `tag`; extend `tools/deck_template.py` so the `steps` and `figure` layouts take a tag too):
   1. rail loads (the consumer table per rail, its sources);
   2. bucks U17-U19 (the LMR51420 equations: on-time, fold-back, ripple, peak current, output
      ripple; the frequency and input corners);
   3. linear regulators U20-U25, U39 (headroom, load, dissipation, derated output capacitance);
   4. thermal model (copper-plane spreading, each part's dissipation, the still-air film
      coefficient; the board picture with the hot parts marked, and its geometry);
   5. temperature audit (how each BOM line's rating, local temperature and class were found);
   6. 12 V input and hot plug (the LTspice circuits `sim/hotplug_input` and `sim/hotplug_jack`:
      the circuit diagram, the cable and source assumptions, the waveforms against the ratings).
   Each group has the four parts of the standard: what was done (Question / Method / Parts
   included / Inputs / Conditions / Limits of the model, with the schematic crop or board picture
   of the parts included); the model (circuit diagram or a block diagram of the calculation with
   the values used); results (the evaluation's own charts, typical and worst case against the
   limit, waveforms for the simulated circuits; an item-slide result is referenced, not redrawn);
   how to run it and view the results (the command that reruns this evaluation alone, where its
   outputs land, how to open them, LTspice through `tools/sim_gui_ltspice.sh` for the hot-plug
   circuits, and the test that checks its headline).
3. Fold in the two review notes from the first look at the deck (2026-12-08): the 12 V current
   slide, a single item that meets, joins "The rest meets its limits"; the Backup divider sentence
   is shortened. Before rebuilding, copy any user-edited `reports/31_power.pptx` to `reports/temp/`
   and fold the edits into the source.
4. Remove `31_power` from `METHODS_PENDING` in `tests/test_deck_standard.py`. Rebuild the deck
   and report, run the tests, update the runbook (`analysis/31_power/README.md`)
   with the per-evaluation commands, and send the built `_ppt.pdf` path in the finish notes.

## Acceptance
- The power deck has a "Methods" divider after "Risks and actions" and before "Backup", and six
  evaluation groups, each tagged "Method N", in the order of step 2.
- Every group has a what-was-done slide with a picture of the parts included (schematic crop with
  the parts highlighted, or the board picture for the thermal model), results, and a how-to-run
  slide (steps layout) whose commands rerun that evaluation alone and say where its output is.
- Both hot-plug circuits are drawn from their committed netlist or `.asc` with each part labelled
  by the refdes it stands for, and their waveforms are shown against the ratings.
- The main section (before Methods) is unchanged except for step 3, and still passes the
  standard; deck 13 still builds and its tests pass.

## Review
- Open `reports/31_power_ppt.pdf` (rebuilt): the Methods section, one group per evaluation; check
  that each group explains what was done, shows the right parts on the schematic crop, shows the
  model and the results, and that the run commands work.
- Say whether this form of methods slides is what later decks (ana-02 to ana-08) should follow.

## Notes
- Runs in a separate clone while ana-02 runs (the user, 2026-12-08, wanted a preview now): it
  lands on its own branch `friday/ana-10` with a PR into `friday/analysis`, so it does not
  interleave with ana-02 on the goal branch; the analysis session merges it after the user
  accepts it.
- Accept changed from user to auto (the user, 2026-12-08, via the orchestrating session: "For
  Ana-10, just consider it auto approved on my end tonight so that you can have everything
  packaged together in the morning."). When it ends done, this session merges `friday/ana-10`
  into `friday/analysis` (`--no-ff`) and pushes, without waiting for a PR review. The Review
  section stays for the user's morning look.

## Out of scope
- New evaluations or changed results: the models and their numbers are ana-01's, unchanged.
- Changes under `kicad/` (goal rule: frozen schematics).
- The methods slides of ana-02 to ana-08: each builds its own in its deck step (goal rule).

## Log

### 2026-12-08
Commits:
- 10ff176 ana-10 step 3: Backup divider sentence shortened (12 V current already joins The rest meets its limits)
- 619dae2 ana-10 step 2 (with steps 3 and 4): Methods section of the power deck, six groups tagged Method 1 to 6
- d049b4b ana-10 step 1: shared picture helpers (schematic crop, board picture, circuit diagram from a netlist or .asc) in tools/pictures.py, with tests and a MANUAL entry
- 91b3982 plan: ana-10 Accept auto (the user, 2026-12-08: auto approved tonight, merged into friday/analysis when done)
Verify: Verify passed: ./run uv run pytest tests/test_deck_standard.py tests/test_power.py tests/test_temperature_audit.py -q && ./run tools/build_report.py analysis/31_power --check
Independent review: no gaps
