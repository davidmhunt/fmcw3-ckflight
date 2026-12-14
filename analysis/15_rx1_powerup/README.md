# 15_rx1_powerup: runbook

rx1-05: on the 1-RX board (`kicad-1rx/` with the rx1-02 changes), do the AD9237 pins with an AVDD + 0.3 V limit
(VIN+, VIN-, CLK, PDWN) pass current into their clamp diodes while the rails come up and go down, does CLK stay
inside its limit at 20, 30 and 40 MSPS, and does the FPGA come up in the DS181 order? Answered with the chosen fixes
F1c (U50), F1d (U51), F3a (R15, R997) and F4e (D8, D9). The board is read headless; nothing under `kicad-1rx/` is
written.

**Superseded by `analysis/32_sequencing` (ana-02).** The canonical power-sequencing model is `analysis/32_sequencing`: it covers
the 2-RX board from its own netlist (LTC2292, the bypass capacitors fitted, derated capacitors, a corner set) and carries the
1-RX fixes F3a, F4e and the 3V0 enables to the 2-RX. This folder is retired: `archive: true` sends a built report to
`reports/archive/`, and `fallback: true` takes it out of the `build_all` set. The last built report of this folder (built
2026-12-09 from the stored results) is in `reports/archive/15_rx1_powerup.pdf`, `.pptx` and `_ppt.pdf` (gitignored, like the
12_rail_loads archive). The 1-RX board is shelved. Its scripts and stored results stay as the 1-RX record, and its tests
(`tests/test_rx1_powerup.py`) stay with them.

The shared models were **copied**, not moved, to `analysis/32_sequencing` in ana-02 step 1: `powerup_sim.py`, `chosen_sim.py`,
`sequence.py`, `bat54c.py` and `passcheck.py` exist in both folders. The 32 copy is the canonical one (edited only in the lines
that name its folder and a docstring); this folder's copy is kept unchanged because the 1-RX scripts here (`clock_sim.py`,
`figures*.py`) and `tests/test_rx1_powerup.py` import it and write their results to this folder, and the 1-RX record has to
reproduce as it was. `test_shared_models_are_the_same_code_in_both_folders` in `tests/test_sequencing.py` fails if the two copies
diverge in anything but those lines, so there is one model, not two. Do not edit these five files here; edit the 32 copy. Its 1-RX numbers that the 2-RX port uses and that change are listed in the correction
note of `docs/board-changes.md` (2026-12-09).

## Rebuild everything

```
./run tools/build_report.py analysis/15_rx1_powerup
```

Runs `figures.py` (which calls `figures_chosen.py`) and builds `reports/15_rx1_powerup.pdf`, `.pptx` and
`_ppt.pdf` (gitignored). It reads the stored results in `sim/` and the CSV files of this folder, so it needs no
simulator: the LTspice steps below are only for rerunning a simulation. It reads the board
`kicad-1rx/fmcw3_1rx.kicad_pcb` headless (pcbnew, through `analysis/13_parts_final/board_geom.py`) for the
placement figures. `deck.yaml` is written from `deck.template.yaml` on every build: edit the template, not the deck.
The deck needs `reports/templates/CPSL@Duke_Template.pptx` (not committed; keep a copy at that path).
`./run tools/build_report.py analysis/15_rx1_powerup --check` validates the deck and the write-up without building.

Order to rerun everything from the inputs: steps 1 to 9 below, then the rebuild. The LTspice steps (3, 5, 6, 7) run
in the `fmcw3-sim` image (the `--sim` mode of `run`); each LTspice run takes about 1 to 60 s, so the full set takes hours.

## Simulations and models

No `.asc`, `.cir` or `.net` file is kept in this folder: every LTspice netlist is generated as text by
`powerup_sim.py` (`netlist_transient()`, `netlist_steady()`) or `clock_sim.py` (`netlist()`), written to a
temporary folder inside the container and run there. So no simulation here opens in the LTspice GUI (Known gaps).

1. **Order map** (`sequence.py`, Python graph walk). Reads the `kicad-1rx/` schematic netlist with `kicad-cli`,
   applies the decided rx1-02 changes of `parts/rx1_changes.csv` on paper (U24 EN and U23 EN from 3V0 through R993
   and R996), and for each ordering the ADC and the FPGA need says whether an enable or power-good chain forces it
   (`design`) or only regulator timing (`timing`, with the margin from the datasheet times: LMR51420 soft start
   3.2 / 4.0 / 5.4 ms and UVLO, `ti-lmr51420-datasheet` p.5; LP5907 turn-on 80 / 150 us, `ti-lp5907-datasheet` p.6;
   LD39200 EN to 90 % 0.1 to 0.3 ms read from Figure 23, `st-ld39200-datasheet` p.13; DS181 order and
   VCCO - VCCAUX 2.625 V, `amd-ds181-artix7-datasheet` p.8, p.9).
   - `./run --native python3 analysis/15_rx1_powerup/sequence.py`
   - Writes `sequence.csv` and `fixes.csv`. Test: `test_order_map_file_marks_every_timing_row_with_a_fix` and the
     fixture-netlist tests in `tests/test_rx1_powerup.py`.
2. **Board room for the 2026-11-25 fix candidates** (`fix_space.py`, a grid search over the real board with
   pcbnew): 0.1 mm grid within 12 mm of an anchor pad, both sides, four orientations, pads plus 0.15 mm clear of
   other copper, courtyards clear. Then the grid router of `analysis/11_board_1rx/route_space.py` routes each placed
   pad (trace 0.15 mm, clearance 0.15 mm, cost length + 2 mm per via).
   - `./run --native python3 analysis/15_rx1_powerup/fix_space.py`
   - `./run --native python3 analysis/11_board_1rx/route_space.py`
   - Writes `place_fix.csv` here and `analysis/11_board_1rx/route_space.csv` (with one PNG per route in
     the `build/` folder of `analysis/11_board_1rx`). No test reads them; `figures.py` stops on a missing row.
3. **Power-up and 12 V removal, no fix ("before", 2026-11-25)** (`powerup_sim.py`, LTspice through spicelib).
   Circuit: 12 V source, the bucks U17 (1V0), U18 (3V8), U19 (5V6) as behavioural LMR51420 subcircuits (`BUCK`:
   UVLO 3.89 / 4.5 V rising, soft start, 3.5 A limit, `ti-lmr51420-datasheet` p.5; the TI model is encrypted), U39
   the TI LP5907-3.0 PSpice model (manifest `ti-lp5907-3p0-pspice`, fetched by `./run tools/fetch_sources.py`),
   U23, U24, U25 as behavioural LD39200 subcircuits (`LD39`: EN 0.5 / 1.2 V, PG at 0.92 / 0.80 VOUT,
   `st-ld39200-datasheet` p.7; start-up delay and time constant fitted to Figure 23, p.13, from
   `ld39200_fig23.csv` by `fit_ld39200()`), U45 the LT6231 subcircuit of LTspice's own `LTC2.lib`, U6 a 3.3 V CMOS
   source with 20 ohm output (`microchip-pl133-37-datasheet` p.2) through R15, PDWN pulled up 90 to 330 uA
   (`amd-ds181-artix7-datasheet` p.3) through R992, and each AD9237 pin as its capacitance (7 pF VIN, 2 pF logic,
   `adi-ad9237-datasheet` p.3, p.4) with clamp diodes to AVDD and AGND (p.10 Figures 4 and 7). Loads are constant
   resistances from `analysis/12_rail_loads/sim/currents.json`; the IF amplitude from
   `analysis/11_board_1rx/sim/adc_input.json`. Sets: 8 power corners x IF zero and full scale, sweeps of the
   assumptions A1 to A9, the candidate fixes F1b to F4b, and the CLK and PDWN steady state at +/-2 % and +/-5 %.
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/powerup_sim.py"` (`--quick`: two corners;
     `--no-sweep`; `--f4b` adds only the F4b fix to the stored file)
   - Writes `sim/powerup.json` (16 main cases, 49 sanity checks). It exits non-zero only when a sanity check
     fails. Test: the LD39200 fit tests in `tests/test_rx1_powerup.py`; the report reads it as the "before".
4. **BAT54C diode model** (`bat54c.py`, Python fit). Fits SPICE Is, N, Rs to the forward curves and Cjo, Vj, M to
   the capacitance curve read from `nexperia-bat54-datasheet` p.3 (Table 7, Figure 1) and p.4 (Figure 3), stored
   in `bat54c_curves.csv`; models typ (25 C curve), weak (Table 7 VF maximum), strong (125 C curve), t85.
   - `./run --native python3 analysis/15_rx1_powerup/bat54c.py` (prints the fits and their errors)
   - Writes nothing; `chosen_sim.py` and `clock_sim.py` import it. Test: `test_bat54c_forward_fit_reproduces_the_sheet_points`,
     `test_bat54c_table7_points`, `test_bat54c_capacitance_and_reverse_current_against_the_sheet`.
5. **Power-up and 12 V removal with the chosen set** (`chosen_sim.py`, LTspice through spicelib, the netlist of
   step 3 with F1c: U50 as a TPS3808 subcircuit (`TPS3808`: VIT 0.84 V +/-1.5 %, hysteresis 1 to 2.5 %, CT-open
   delay 12 / 20 / 28 ms, VPOR 0.8 V, `ti-tps3808-datasheet` p.3 Table 4-1, p.6, p.7), F3a (R15 68 ohm, R997
   680 ohm) and F4e (D8, D9 with the `bat54c.py` models)). Sets: main (8 corners x IF zero / full scale x U39 TI
   model / one-way), TPS3808 early and late, BAT54C weak, weak with a strong AD9237 clamp, strong, the VPGMIN sweep
   (A6), and the PDWN low level.
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/chosen_sim.py"` (`--quick`, `--jobs N`)
     writes `sim/chosen.json` (130 transient runs, 642 sanity checks).
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/chosen_sim.py --f1d"` adds U51
     (TPS3808G18, VIT 1.67 V on 1V8, RESET on the U25 EN node) and writes `sim/chosen_f1d.json` (114 runs, 672
     sanity checks: main, the four supervisor-end combinations, VPGMIN).
   - Tests: `test_pass_check_holds_on_the_chosen_set`, `test_power_up_never_over_avdd_plus_0p3_with_the_chosen_set`,
     `test_the_extreme_combinations_that_do_not_pass_are_the_documented_ones`, `test_pdwn_low_level_against_vil`,
     `test_u23_en_is_released_td_after_1v0_passes_vit`, `test_f1d_holds_the_fpga_power_up_order_in_every_case`,
     `test_f1d_closes_a6_that_f1c_alone_left_open`, `test_pass_check_on_the_saved_f1d_traces` (it runs
     `passcheck.py` on the stored 400-point traces).
6. **F4a check (declined fix)** (`f4a_vin_rerun.py`, LTspice through spicelib): the rx1-02 settling and IF
   response of `analysis/11_board_1rx/adc_input_sim.py` rerun with the VIN series resistor at 49.9, 200 and
   499 ohm.
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/f4a_vin_rerun.py"`
   - Writes `sim/f4a_vin.json`, read by the declined-fixes table. No test reads it.
7. **CLK in steady state** (`clock_sim.py`, LTspice through spicelib): U6 output (3V3D swing, 20 ohm, edge 1 / 2 /
   3 ns, duty 45 / 50 / 55 %, `microchip-pl133-37-datasheet` p.3) through R15 into the CLK node with R997, the
   AD9237 pin (2 pF and its clamps) and D9A, at 20, 30 and 40 MSPS, supplies nominal, +/-2 % and +/-5 %, for the
   chosen fix, F3a without the diode, and the board before. Measures high level against 3V0 + 0.3 V, pulse widths
   at 1.4 V against 8.8 ns (`adi-ad9237-datasheet` p.5 Table 4), slew and diode currents.
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/15_rx1_powerup/clock_sim.py"` (`--quick`, `--jobs N`)
   - Writes `sim/clock.json` (165 rows, 166 checks). Tests: `test_clock_steady_state_rows_follow_their_definitions`,
     `test_clock_before_f3a_is_over_the_limit_at_the_supply_ends`.
8. **Clock jitter** (`clock_jitter.py`, Python, no simulator). SNR_jitter = -20 log10(2 pi f tj)
   (`adi-ad9237-datasheet` p.19); aperture jitter 0.5 ps (p.5); Y2 phase noise integrated from the chart of
   `epson-tg2520smn-datasheet` p.11; PL133-37 additive 80 fs (`microchip-pl133-37-datasheet` p.4); added jitter
   from clock-net noise = noise / slew at 1.4 V (slew from `sim/clock.json`); sources added in rss. Also the MODE
   level from R91 / R92 and the 70 kohm pull-down (`adi-ad9237-datasheet` p.21).
   - `./run uv run python analysis/15_rx1_powerup/clock_jitter.py`
   - Writes `sim/clock_jitter.json`. Tests: `test_snr_jitter_formula`, `test_clock_jitter_table_follows_the_formula`,
     `test_added_jitter_is_noise_over_slew`, `test_clock_starts_to_matter_frequencies_follow_from_the_jitter`,
     `test_mode_level_is_two_thirds_avdd`.
9. **Room and routes for the chosen parts** (`chosen_space.py`, pcbnew grid search and the grid router of
   `analysis/11_board_1rx/route_space.py`): U50 and U51 (SOT-23-6, KiCad library footprint) on a board-fixed
   0.05 mm grid, D8, D9 (SOT-23) and R997 (0402) on a 0.1 mm grid, pads 1.0 mm inside the outline; then the top-edge
   sweep (edge moved up 0 to 3 mm in the computed outline only) and both supervisors at once.
   - `./run --native python3 analysis/15_rx1_powerup/chosen_space.py` (`--board PCB`, `--edge-only`,
     `--pair-only`, `--exts`, `--out-dir`)
   - Writes `place_chosen.csv`, `route_chosen.csv`, `place_edge.csv`, `place_edge_pair.csv`. Tests:
     `test_top_side_search_keeps_the_pads_off_the_board_edge`, `test_top_edge_search_gives_the_minimum_extension_for_each_supervisor`,
     `test_both_supervisors_fit_the_top_side_together_only_with_the_edge_moved`, `test_f1d_part_is_in_the_chosen_space_search`.
   - To look at a spot: open `kicad-1rx/fmcw3_1rx.kicad_pcb` in the KiCad PCB Editor on the host (`pcbnew` or the
     KiCad project manager) and go to the x, y of the row in `place_chosen.csv` or `place_edge.csv`.

`passcheck.py` holds the pass checks on waveforms (pin within AGND - 0.3 V and AVDD + 0.3 V, start after 3V0, FPGA
order, VCCO - VCCAUX); it has no command of its own: the tests run it on fixtures and on the stored traces.

## Inputs and sources

- Board and schematic: `kicad-1rx/fmcw3_1rx.kicad_sch` and `kicad-1rx/fmcw3_1rx.kicad_pcb`, read headless.
- `parts/rx1_changes.csv` (the rx1-02 changes and the chosen fixes, rows rx1-098 to rx1-103), `parts/final_parts.csv`.
- Data read from datasheet figures: `ld39200_fig23.csv` (`st-ld39200-datasheet` p.13 Figure 23) and
  `bat54c_curves.csv` (`nexperia-bat54-datasheet` p.3 Table 7, Figures 1 and 2; p.4 Figure 3).
- Other analyses: `analysis/12_rail_loads/sim/currents.json` (loads), `analysis/11_board_1rx/sim/adc_input.json`
  (IF gain), `analysis/11_board_1rx/adc_input_sim.py` (step 6), `analysis/11_board_1rx/route_space.py` and
  `analysis/11_board_1rx/place_space.py` (search and router).
- Vendor models: the TI LP5907-3.0 PSpice model (`ti-lp5907-3p0-pspice`, file datasheets/files/ti/snvmap8.zip,
  not committed: `./run tools/fetch_sources.py` fetches it); the LT6231 subcircuit from LTspice's `LTC2.lib` in the
  `fmcw3-sim` image. Behavioural subcircuits (bucks, LD39200, TPS3808) are text in `powerup_sim.py`.
- Datasheets by manifest id and page: `adi-ad9237-datasheet` (p.3, p.4, p.5, p.7, p.10, p.19, p.21),
  `ti-tps3808-datasheet` (p.3, p.4, p.6, p.7), `nexperia-bat54-datasheet` (p.1 to p.4), `ti-lp5907-datasheet` (p.3,
  p.5, p.6), `st-ld39200-datasheet` (p.7, p.8, p.9, p.13), `ti-lmr51420-datasheet` (p.3, p.5),
  `amd-ds181-artix7-datasheet` (p.3, p.8, p.9), `microchip-pl133-37-datasheet` (p.2, p.3, p.4),
  `epson-tg2520smn-datasheet` (p.1, p.5, p.11), `adi-ltc2293-2292-2291-datasheet` (p.5).
- The step notes: `runs/rx1-05/notes.md` (untracked).

## Outputs

- `sim/` (committed): `powerup.json` (before), `chosen.json` (F1c, F3a, F4e), `chosen_f1d.json` (with F1d),
  `clock.json`, `clock_jitter.json`, `f4a_vin.json`.
- Folder CSV (committed): `sequence.csv`, `fixes.csv`, `place_fix.csv`, `place_chosen.csv`, `route_chosen.csv`,
  `place_edge.csv`, `place_edge_pair.csv`.
- `build/` (generated): the 2026-11-25 tables and figures (`order_on.csv`, `pins.csv`, `clamp.csv`, `steady.csv`,
  `fixes_all.csv`, `lay03.csv`, `powerup.png`, `removal.png`, ...), the chosen-set figures (`power_tree.png`,
  `timeline_up.png`, `timeline_down.png`, `f1c_result.png`, `f1d_result.png`, `sup_place_bottom.png`,
  `sup_place_top.png`, `u51_place_bottom.png`, `f3a_place.png`, `f4e_place.png`, `removal_chosen.png`,
  `clk_ss.png`, `jitter_snr.png`), their tables (`cases_up_chosen.csv`, `cases_down_chosen.csv`,
  `cases_diodes_chosen.csv`, `sets_chosen.csv`, `f1d_vs_step4.csv`, `vpgmin_f1d.csv`, `sup_pick.csv`, ...) and
  `build/facts.json` (every number of `writeup.md` and the deck).
- `deck.yaml` (written from `deck.template.yaml`), `writeup.md`, and `reports/15_rx1_powerup.pdf`, `.pptx`,
  `_ppt.pdf` (built, not committed).

## Tests

All in `./run uv run pytest tests/test_rx1_powerup.py -q` (no simulator, no KiCad):

- Power-up passes in the 32 main cases, no pin over AVDD + 0.3 V: `test_power_up_never_over_avdd_plus_0p3_with_the_chosen_set`,
  `test_pass_check_holds_on_the_chosen_set`.
- 12 V removal: clamp current under 10 uA except the weak BAT54C with the strong AD9237 clamp:
  `test_the_extreme_combinations_that_do_not_pass_are_the_documented_ones`.
- FPGA power-up order by design with F1c and F1d, A6 covered: `test_f1c_holds_the_fpga_power_up_order_by_design`,
  `test_f1d_holds_the_fpga_power_up_order_in_every_case`, `test_f1d_closes_a6_that_f1c_alone_left_open`,
  `test_f1d_power_up_pins_are_those_of_step_4`.
- CLK steady state under 3V0 + 0.3 V at 20, 30 and 40 MSPS, pulse width against 8.8 ns:
  `test_clock_steady_state_rows_follow_their_definitions`.
- Jitter table and where the clock path starts to matter: `test_clock_jitter_table_follows_the_formula`,
  `test_clock_starts_to_matter_frequencies_follow_from_the_jitter`.
- PDWN low level with D9B: `test_pdwn_low_level_against_vil`.
- Supervisor spots and the top-edge extension: `test_top_edge_search_gives_the_minimum_extension_for_each_supervisor`,
  `test_both_supervisors_fit_the_top_side_together_only_with_the_edge_moved`.
- Model fits: `test_ld39200_ramp_fit_matches_the_plot_points`, the `test_bat54c_*` tests, `test_tps3808_parameters_match_the_sheet`,
  `test_tps3808g18_parameters_match_the_sheet`.
- Every `{{fact:...}}` of the deck template and the write-up is a fact the build wrote:
  `test_deck_template_placeholders_are_facts_of_the_report` (skipped until `build/facts.json` exists).

## Known gaps

- No openable LTspice schematic: the netlists of steps 3, 5, 6 and 7 are generated in a temporary folder inside the
  container (/tmp/rx1_powerup_sim/src/TAG.net for steps 3 and 5) and removed with it, and no `.asc` is drawn. The
  circuit can be read in `netlist_transient()` and `netlist_steady()` of `powerup_sim.py` and `netlist()` of
  `clock_sim.py`.
- Behavioural models without a vendor model: LMR51420 (TI model encrypted), LD39200 (ST publishes none), TPS3808
  (built from its sheet), the AD9237 clamp diodes (the sheet gives no clamp current; swept weak / typ / strong,
  A1), the BAT54C (fitted; Nexperia gives no SPICE model).
- `sim/f4a_vin.json` and the "before" `sim/powerup.json` have no test of their own numbers beyond the run's
  sanity checks.
- `powerup_sim.py` saves 400 points per trace; the figure time axes are rebuilt from them.
- Par-19 run (2026-12-03), reruns that do not reproduce their committed result (the changed files were not
  committed):
  - Step 1 (`sequence.py`) stops on an assertion (`sequence.py` line 507, `on-3V0-3V3A` class today) when it reads
    today's `kicad/`, and a run that completes would change `sequence.csv` (the `class_today` column of three rows
    reads `design` where the committed file has `timing`).
  - Step 3 (`powerup_sim.py`) rewrites `sim/powerup.json` with other trace points and three new `case` keys (`sch`,
    `tps`, `bat`, `timeout_s`): the stored file was written by an earlier version of the script.
  - Step 5 (`chosen_sim.py`) rewrites `sim/chosen.json`: 642 checks pass, but LTspice's adaptive time steps give other
    saved points of the 400-point traces (137 runs with 13 reruns where the file says 130). `sim/chosen_f1d.json`,
    `clock.json` and `f4a_vin.json` reproduce exactly.
  - Run times: step 3 about 11 minutes, step 5 23 minutes, step 5 `--f1d` 31 minutes, step 9 (`chosen_space.py`) 3.4
    hours (it reproduces its four CSV files exactly).
  - `./run tools/fetch_sources.py` (about 1 s) rewrites the tracked `datasheets/manifest.yaml` and
    `docs/user-fetch.md` with the download results of the day (several vendor hosts answer 403 or a licence page); the
    files were restored. `./run tools/build_report.py analysis/15_rx1_powerup --check` passes (54 slides, 12 s).
- Results that need hardware: the LD39200 PG at low VIN (A6), the U25 EN node in the first millisecond (A16), the
  1V8 and 3V3D ramps against DS181 Table 7, the real noise on the clock net; lay-03 measures them.
