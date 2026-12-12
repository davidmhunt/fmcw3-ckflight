# 16_adc_2rx: runbook

par-15: can the 2-RX board's U8 (LTC2292, no JLC stock) become the JLC-stocked AD9238BSTZ-65? Three questions on
the real 2-RX board: the power budget with the AD9238 at 40 MSPS (and the U39 options), the A1 (multiplexed) and A2
(both ports) routing study with Freerouting, and whether the U45 stage drives the AD9238 input on both channels.
Every placement, pin map and route is a proposal; `kicad/` is read, never written.

**The power part is superseded by `analysis/31_power` (ana-01).** Step 3 below (the power budget, the U39 options,
`power.py`) is a what-if for the AD9238 on the 2-RX board; the canonical power-tree model of the board as it stands is
`analysis/31_power`. The power files (`power.py`, `sim/power.json`, `power_rails.csv`) stay as the record of the AD9238
what-if and because other analyses read them; nothing in them is updated. The routing and input-stage parts are not affected.

**The input-stage model (`adc_input.py`, `sim/adc_input.json`) is superseded by `analysis/34_if_adc` (ana-04).** The
canonical IF and ADC input model for the 2-RX board (the LTC2292 after par-20) is `analysis/34_if_adc`; this folder's
AD9238 input stage is kept as the record of that what-if and is not updated. This folder keeps its routing study
(`route.py`, the A1 and A2 results); its tests stay. `adc_input.py` is kept, not deleted, until ana-11 archives this folder as a whole:
this folder's `figures.py` and `power.py` read its results and `tests/test_par15_adc.py` tests them; both move to the archive folder with the folder (ana-11).

## Rebuild everything

```
./run tools/build_report.py analysis/16_adc_2rx
```

Runs `figures.py`, which reads `sim/power.json`, `sim/route.json`, `sim/route_geom.json`,
`sim/route_iterations.json` and `sim/adc_input.json` and writes `build/facts.json`, the `build/*.csv` tables and
`deck.yaml`, then builds `reports/16_adc_2rx.pdf`, `.pptx` and `_ppt.pdf` (gitignored). No simulator, router or
pcbnew is needed: the figures `build/route_*.png` and `build/adc_input_settling_noise.png` are redrawn from the
stored JSON (`route.py --figures-only`, `adc_input.py --figures`) when they are missing. A few minutes. `deck.yaml`
is written by `figures.py`: edit `figures.py`, not the deck. The deck needs
`reports/templates/CPSL@Duke_Template.pptx` (not committed; keep a copy at that path).

Order to rerun everything from the inputs: step 1 (routing, about 10 minutes per run, the runs in parallel), step 2
(LTspice, then the native stage), step 3 (power, which reads the routed load and the VCM divider of steps 1 and 2),
then the rebuild.

## Simulations and models

No `.asc`, `.cir` or `.net` file is kept in this folder: the LTspice netlists of step 2 are generated as text by
`adc_input.py` (`netlist()`) in a temporary folder inside the container (Known gaps). The routed boards of step 1
are KiCad boards and open in the KiCad GUI.

1. **Routing study A1, A2, A2m and the flexible placements A2f, A2mf** (`route.py`: KiCad pcbnew for the scratch
   boards, Freerouting v2.5.0 for the routes, `kicad-cli pcb drc` for completion and new DRC items). For each run it
   copies `kicad/fmcw3.kicad_pcb` to `build/route/RUN/`, removes the LTC2292 and its own parts, places a proposed
   LQFP-64 at the U8 centre with the input networks, reference and supply capacitors and 22 ohm series arrays
   (AD9238 pinout `adi-ad9238-datasheet` p.8 Fig. 3, p.9 Table 6; reference scheme p.19 Fig. 35), prunes the
   copper the removal leaves dangling, exports a Specctra DSN (pcbnew `ExportSpecctraDSN`), routes it with the
   Freerouting jar in the `fmcw3-tools` image (autorouter only, optimizer off, runs in parallel), imports the session
   (`ImportSpecctraSES`) and analyses the routed board: nets routed (from DRC, not the router log), lengths, vias,
   clock skew against 100 ps (`adi-ad9238-datasheet` p.19), keep-outs from the clock and analog nets, impedance
   (IPC-2141 estimate) and critical length at an assumed 1 ns edge. The pin map uses free bank-35 I/O read from the
   package file of `amd-ds181-artix7-datasheet`'s device (`xc7a100tftg256pkg.txt`, fetched into
   datasheets/files/amd/, not committed).
   - `./run --native python3 -I analysis/16_adc_2rx/route.py` (`--runs a1,a2,a2m,a2f,a2mf`, `--passes N`,
     `--prep-only`, `--analyse-only`, `--figures-only`, `--flex-variant N`, `--explore`, `--merge`,
     `--skip-route`); it starts the router itself, in the `fmcw3-tools` image (the `--docker` mode of `run`, `java -jar` on
     the jar at /opt/freerouting).
   - Writes `sim/route.json` (per run: nets wanted and routed, open nets and why, lengths, skew, DRC by type, the
     plan), `sim/route_geom.json` (copper near U8 for the figures) and `build/route/RUN/` (scratch board,
     `RUN.dsn`, `RUN.ses`, router log, routed board, DRC JSON). Freerouting is not deterministic: a second sample
     on identical input differs; the samples are in `sim/route_iterations.json`.
   - To look at a routed board: open `build/route/a1/fmcw3_a1_routed.kicad_pcb` (or `a2`, `a2m`, `a2f`, `a2mf`) in
     the KiCad PCB Editor on the host (`pcbnew` on that file); probe the U8 escape routes, the /ADC_CLK branches
     (CLK_A, CLK_B, MUX_SELECT through R21) and the open nets listed in `build/route_open.csv`.
   - Tests: `test_route_facts_equal_route_json`, `test_pinmap_uses_free_io_of_3v3d_banks_no_ball_twice`,
     `test_run_lists_requested_nets`, `test_flexible_runs_list_every_moved_part`,
     `test_scratch_boards_cleaned_of_dangling_copper`, `test_rules_row_ranges_cover_every_run_named`,
     `test_repeat_samples_recorded` in `tests/test_par15_adc.py`.
2. **Input drive of both channels** (`adc_input.py`, LTspice through spicelib, the analysis 11 method of
   `analysis/11_board_1rx/adc_input_sim.py`, whose runner it imports). One netlist holds both channels of the 2-RX:
   mixer IF port as a Thevenin source (49.9 ohm || 120 ohm per side, `adi-adl5802-datasheet` p.3), the IF filter,
   U45 (LTspice's LT6231 subcircuit, `LTC2.lib`), R97 to R100 49.9 ohm, C163 to C168 100 pF and the ADC input as a
   switched-capacitor load (AD9238: 7 pF per pin, 5 pF switched per side, `adi-ad9238-datasheet` p.4, p.16
   Fig. 32; LTC2292 today: `adi-ltc2293-2292-2291-datasheet` p.16). Cases: today (LTC2292, its VCM outputs),
   ad9238 (one 1 k / 1 k divider from 3V0 per channel, the proposal), shared (one divider), ad9238_33 (AVDD 3.3 V).
   Runs: operating point, AC, crosstalk, noise and transients at -1 dBFS (settling with the sample capacitor kept or
   reset, switch Ron 10 / 50 / 200 ohm, 3x overdrive). The native stage adds the datasheet numbers (SNR 70.3 dBc at
   -0.5 dBFS, p.5; noise 0.27 LSB, p.4; SFDR, crosstalk) and derives settling error, clip margin and dynamic range
   (noise from SNR, `analysis/11_board_1rx/adc_numbers.py`).
   - `./run --sim sh -c "xvfb-run -a python3 -u analysis/16_adc_2rx/adc_input.py --sim"` writes
     `sim/adc_input_sim.json` (44 LTspice runs; env `PAR15_SIM_JOBS` sets the parallel runs, default 6).
   - `./run --native python3 analysis/16_adc_2rx/adc_input.py --check` reads it and writes `sim/adc_input.json`
     (`--check` asserts the 49 hand-calculation and traceability checks; `--figures` draws
     `build/adc_input_settling_noise.png`).
   - Test: `test_input_facts_equal_input_json` in `tests/test_par15_adc.py`.
3. **Power budget and the U39 options** (`power.py`, a Python model on the analysis 12 consumer walk:
   `analysis/12_rail_loads/consumers.py`, `analysis/12_rail_loads/currents.py`,
   `analysis/12_rail_loads/loads.py`). The AD9238 rows replace the LTC2292 rows:
   AVDD 575 mW at 40 MSPS read from `adi-ad9238-datasheet` p.13 Fig. 26 (typ) and 698 mW from p.4 (bound), DRVDD
   from p.4 scaled and the p.18 formula IDRVDD = V x CLOAD x f x N with CLOAD from `sim/route.json`, the VCM
   divider from `sim/adc_input.json`. Buck efficiency read from `ti-lmr51420-datasheet` p.7 graphs; LDO limits and
   junction temperatures (`ti-lp5907-datasheet` p.4, p.5; `ti-tlv755p-datasheet`; `richtek-rt9013-datasheet` p.2,
   p.3, p.4, p.7).
   - `./run python3 analysis/16_adc_2rx/power.py --check` (`--show`; `--jlc` re-reads the U39 option stock from the
     cached JLC parts database, which changes the stored numbers)
   - Writes `sim/power.json`. Tests: `test_power_facts_equal_power_json`, `test_power_uses_the_routed_load`,
     `test_rt9013_datasheet_is_used`, `test_u39_table_has_psrr_and_keepout_has_every_run`.

## Inputs and sources

- `kicad/fmcw3.kicad_pcb` (copied for the scratch boards, never written) and the `kicad/` netlist.
- `analysis/12_rail_loads/`: the power model (`analysis/12_rail_loads/currents.py`,
  `analysis/12_rail_loads/loads.py`) and its consumer list `analysis/12_rail_loads/sim/consumers.json`.
- `analysis/11_board_1rx/adc_input_sim.py` and `analysis/11_board_1rx/adc_numbers.py`: the input method and the
  LTC2292 numbers.
- Router: Freerouting v2.5.0 jar (`freerouting-2.5.0-jar` in `software/manifest.yaml`, in the `fmcw3-tools` image).
- Datasheets by manifest id and page: `adi-ad9238-datasheet` (Rev. D: p.4, p.5, p.6, p.7, p.8, p.9, p.13, p.15,
  p.16, p.17, p.18, p.19, p.23, p.34), `adi-ltc2293-2292-2291-datasheet` (p.2, p.3, p.4, p.15, p.16),
  `adi-adl5802-datasheet` (p.3), `adi-lt6232-datasheet` (p.3), `ti-lp5907-datasheet` (p.4, p.5),
  `ti-tlv755p-datasheet` (p.3 to p.6), `richtek-rt9013-datasheet` (p.2, p.3, p.4, p.7), `ti-lmr51420-datasheet`
  (p.7), `st-ld39200-datasheet` (p.1), `tdk-mpz2012s101a-datasheet` (p.1), `coilank-aps-series-datasheet` (p.6),
  `amd-ds181-artix7-datasheet` (p.3).
- Firmware facts: `docs/directives/fnd-01.md` (survey of `davidmhunt/fmcw3-ckflight-fw`, read only).
- The step notes: `runs/par-15/notes.md` (untracked), including the native Freerouting crash log.

## Outputs

- `sim/` (committed): `power.json`, `route.json`, `route_geom.json`, `route_iterations.json`,
  `adc_input_sim.json`, `adc_input.json`.
- `build/` (generated): `build/route/` (scratch and routed boards per run), the figures `route_a1_layers.png`,
  `route_a2_layers.png`, `route_a2m_layers.png`, `route_a2f_layers.png`, `route_a2mf_layers.png`,
  `route_pinmap.png`, `route_lengths.png`, `adc_input_settling_noise.png`, the tables (`power_rails.csv`,
  `thermal.csv`, `u39_options.csv`, `route_runs.csv`, `route_open.csv`, `route_drc.csv`, `route_repeat.csv`,
  `flex_moves.csv`, `flex_iterations.csv`, `keepout.csv`, `rules.csv`, `input.csv`, `decisions.csv`,
  `changes.csv`, ...) and `build/facts.json`.
- `deck.yaml` (written by `figures.py`), `writeup.md`, and `reports/16_adc_2rx.pdf`, `.pptx`, `_ppt.pdf` (built,
  not committed).

## Tests

`./run uv run pytest tests/test_par15_adc.py -q` rebuilds the facts with `figures.py` and compares them with the
JSON:

- Power (U39 load and margin, AVDD typical and bound, junction temperatures, the recommendation):
  `test_power_facts_equal_power_json`.
- Routing (nets routed of wanted, longest net, vias, new DRC errors, clock skew, port A balls):
  `test_route_facts_equal_route_json`; the pin map is legal: `test_pinmap_uses_free_io_of_3v3d_banks_no_ball_twice`;
  no shorts and the DRC types per run: `test_scratch_boards_cleaned_of_dangling_copper`.
- Input (common mode, non-linear settling error, dynamic-range loss): `test_input_facts_equal_input_json`.
- Every fact of the write-up is defined: `test_writeup_facts_all_defined`; the deck carries the run counts:
  `test_deck_carries_the_run_counts`.
- The input stage's own checks: `./run --native python3 analysis/16_adc_2rx/adc_input.py --check`; the power
  model's: `./run python3 analysis/16_adc_2rx/power.py --check`.

## Known gaps

- No openable LTspice schematic for the input runs: the netlists are generated in /tmp/par15_adc_sim inside the
  container and removed with it; no `.asc` is drawn. The circuit is `netlist()` in `adc_input.py`.
- The Freerouting GUI is not wired into `run` (the router runs headless in `fmcw3-tools`); the routed boards open in
  KiCad instead.
- Freerouting is not deterministic: a rerun of step 1 gives a different sample (up to several nets of completion),
  so it changes `sim/route.json`; the committed file is the first sample.
- Par-19 run (2026-12-03): step 1 took 11 minutes and rewrote `sim/route.json` and `sim/route_geom.json` with another
  sample (as above); the files were restored, not committed. Steps 2 and 3 reproduce `sim/adc_input.json` and
  `sim/power.json` exactly.
- The scratch boards under `build/route/` are not committed; step 1 recreates them (or `--prep-only`).
- Graph readings, stated as such: AVDD power (p.13 Fig. 26), the LMR51420 efficiency (p.7), the RT9013 PSRR (p.7).
- No IBIS model on file (`adi-ad9238-ibis` is a user-fetch row of `docs/user-fetch.md`): the edge rate is assumed.
- Not modelled: the RF chain noise at the pins, charge injection, the AD9238 supply rejection.
