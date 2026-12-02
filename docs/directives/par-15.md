# par-15: 2-RX ADC change to the AD9238: power budget, A1/A2 routing study and input check, as a report
Status: proposed
Goal: parts
Node: any
Deliverable: doc
Accept: user
Verify: ./run tools/build_report.py analysis/16_adc_2rx --check && ./run uv run pytest tests/test_par15_adc.py tests/test_manual.py -q && ./run tools/fetch_sources.py --check
Hardware: none

## Goal
The LTC2292 (2-RX U8) is hard to source; JLC has 0, so it needs the sourcing service. The user is
leaning to the JLC-stocked AD9238BSTZ-65 (C514277, dual 12-bit, LQFP-64), either in its multiplexed
mode on today's 12-bit bus (A1) or with both output ports on separate buses (A2, the user's
preference if it routes). The temporary deck `reports/temp/adc_alt/adc_alternatives_2026-12-02.pptx`
made the case on datasheets and a quick escape check. This directive answers the three questions
that decide it, on the real 2-RX board and with the repo's methods, in one report
(`analysis/16_adc_2rx`, `reports/16_adc_2rx.pdf` and deck):
1. Power: what the AD9238 does to every 2-RX rail (3V0/U39, 3V8 and up to the 12 V input) and to
   the temperatures of U39 and U8, and which U39 options fit (JLC-stocked first).
2. Routing: whether A2's second bus and every other AD9238 net can be routed on the 6-layer board,
   and what A1 needs for comparison: a placement, a pin map to U30, route completion, lengths,
   vias, layers, DRC, and the rules (termination, impedance, timing, keep-outs).
3. Input: whether the U45 stage drives the AD9238 input (settling, common mode, noise) as analysis
   11 showed for the AD9237, with the VCM bias the AD9238 needs (it has no VCM output).
It holds when the report answers each question with numbers traced to datasheets or to scripts in
the repo, and states the user's decisions it leaves open (A1 or A2; U39 kept or replaced).

## Steps
1. Preconditions and sources. Stop with `blocked` if rx1-03 and par-12 are neither done nor
   awaiting review. Commit the `adi-ad9238-datasheet` manifest entry fetched on 2026-12-02 (Rev. D,
   web.archive.org capture; `datasheets/files/adi/ad9238.pdf`). Add through `tools/fetch_sources.py`
   any other source a later step cites (the LP5907 and any LDO candidate's datasheet, ADI's AD9238
   IBIS model if analog.com publishes one; a form or login wall goes to `docs/user-fetch.md`).
   Record the AD9238BSTZ-65 JLC and DigiKey stock with `parts/watch.py` (add the AD9238 rows to
   `parts/watch.csv`, `role` substitute for U8).
2. [heavy] Power budget, `analysis/16_adc_2rx/power.py`, reusing `analysis/12_rail_loads`
   (`consumers.py`, `currents.py`, `loads.py`) with a 2-RX variant in which U8 is the AD9238-65 at
   40 MSPS and the new VCM bias divider is on 3V0. Heavy because: the LDO-chain currents propagate
   up through bucks with efficiency, and the AD9238 current at 40 MSPS is read from a graph.
   - AD9238 load from `adi-ad9238-datasheet`: AVDD from p.13 Fig. 26 at 40 MSPS (state it is read
     from a graph), bounded by the p.4 sine-input maximum; DRVDD on 3V3D from p.4 and the p.18
     CLOAD x f x N formula with the routed load per output from step 3 (or 5 pF until it exists).
   - Per rail: today (LTC2292) against AD9238, typical and bound, against each regulator's rating:
     U39 (LP5907-3.0, 250 mA), the 3V8 source, the 3V3D regulator, and the 12 V input total.
   - Thermal: U39 dissipation (3V8 in) and junction temperature from its datasheet theta-JA; AD9238
     junction temperature (54 C/W LQFP, p.7) at 25 C and 85 C ambient.
   - U39 options, JLC-stocked first (Basic, then Extended): keep the LP5907; a 3.0 V low-noise LDO
     of 500 mA or more, pin-compatible SOT-23-5 preferred, each with output noise and PSRR against
     the LP5907 (the ADC supply noise matters) and stock for 3 boards; or AVDD at 3.3 V (an
     LP5907-3.3 or similar) and what that does to the clock and strap input limits (inputs rated to
     AVDD + 0.3 V, p.7). Recommend one, labelled as a recommendation; the choice is the user's.
3. [heavy] Routing study, `analysis/16_adc_2rx/route.py`, on a scratch copy of the board under
   `analysis/16_adc_2rx/build/route/` (gitignored; `kicad/` is never written). Heavy because: it
   builds a placement and pin map, runs a router and judges the result against DRC and timing.
   - Router: Freerouting (open source, GPLv3), its latest release that is at least two weeks old,
     recorded in `software/manifest.yaml` with its sha256 through `tools/fetch_sources.py --add
     --manifest software/manifest.yaml`, run headless with the system Java (OpenJDK 21 is installed)
     through `./run --native`. Add it to `MANUAL.md` (repo rule). KiCad's own `ExportSpecctraDSN`
     and `ImportSpecctraSES` (pcbnew Python) move the board in and out. If Freerouting cannot run,
     say so and fall back to the escape planner of `reports/temp/adc_alt/routing.py` (moved into
     the analysis), extended to whole nets.
   - Scratch placement (a proposal, labelled as such; placement is the user's): remove U8 and the
     LTC2292-only parts (MODE/SENSE straps R91-R93, R20; VCMA/VCMB caps C63, C216, C219 and their
     VCMB counterparts per the netlist); place `Package_QFP:LQFP-64_7x7mm_P0.4mm` at the U8 centre at
     180 degrees (analog pins 1-16 facing U45); move the channel A and B input networks (R97-R100,
     C163-C168) and the reference caps to the analog side; place the series resistor arrays
     (`Resistor_SMD:R_Array_Convex_4x0402`), the DRVDD and AVDD decoupling (0.1 uF per pin plus
     10 uF, p.9) and the REFT/REFB/VREF caps (p.19-20). Keep every other part and route as it is.
   - Pin map to U30: port B on today's routed balls (L2 ... E2, C2 OFA, M1 OFB); port A on free I/O
     of bank 35 (VCCO 3V3D, `datasheets/files/amd/xc7a100tftg256pkg.txt`), bank 34 if needed, chosen
     to avoid crossings. For A2 also try the variant that puts OEB_A/OEB_B on one pin and
     PDWN_A/PDWN_B on another. Every assignment is a proposal for par-16 and the firmware pin
     constraints.
   - Route the changed nets with every existing route locked: A2 (24 data, OTR_A, OTR_B, OEB,
     PDWN, clocks, MUX_SELECT high) and A1 (port A only, MUX_SELECT on the clock net) as separate
     runs. Board rules as they are (0.1016 mm clearance, the 0.46/0.2 mm via); escape traces
     0.127-0.2 mm.
   - Report per run: nets routed of nets wanted; length per net, the longest, and the spread per
     bus; vias per net; layers used; `kicad-cli pcb drc` on the scratch board against the 2-RX DRC
     baseline (new violations only); the closest approach of any data net to `/ADC_CLK` and to the
     analog inputs; the layer-change vias without a GND via within 1 mm.
   - Rules check, each with its source: series termination 22-33 ohm at the ADC (the AD9238 has no
     output resistor; its evaluation boards use 22 ohm, p.23 and p.34), the capture timing per
     option from tPD 2.0-6.0 ns (p.6) and the routed lengths (one edge for A2; the half-period
     window for A1), the impedance of the trace widths used (stackup from the board file, IPC-2141
     estimate) and whether any line is long enough to need it; clock skew for A1 (CLK_A, CLK_B,
     MUX_SELECT under 100 ps, p.18) and A2 (+/-1 ns, p.17). If an IBIS model is on file, run the
     longest routed net with 22 and 33 ohm; otherwise state the edge-rate assumption.
   - Figures: the scratch placement and routes per layer for A1 and A2, the pin map on the U30 ball
     grid, and the lengths per net.
4. [heavy] Input check, `analysis/16_adc_2rx/adc_input.py`, the analysis 11 method
   (`analysis/11_board_1rx/adc_input_sim.py`, `adc_numbers.py`) with the AD9238 input (5 pF
   switched-capacitor SHA per side, 7 pF per pin, p.4 and p.16 Fig. 32) on both channels of the
   2-RX input network. Heavy because: an LTspice transient and noise run with a switched load.
   - VCM bias for U45 (the LTC2292 drove /ADC_VCMA and /ADC_VCMB; the AD9238 has none): a divider
     from 3V0 as the 1-RX R990/R991 (1.5 V, mid-supply, inside VREF/2 to (AVDD + VREF)/2, p.16), one
     per channel or one shared, with its decoupling; its 3V0 current goes into step 2.
   - Settling within half a 40 MHz period, common mode at the pins, clipping against the -0.3 V to
     AVDD + 0.3 V limit (p.7), and noise at the pins with the U45 stage: dynamic range before and
     after decimation by 20, against the LTC2292 (the temporary deck gave +0.18 dB; recompute).
   - SFDR and crosstalk in context: the datasheet numbers against the LTC2292 (90 dB and -110 dB,
     `adi-ltc2293-2292-2291-datasheet` p.3) and what each means for range ghosts and angle error,
     with SHARED_REF low (independent references, better isolation, p.19).
5. Report `analysis/16_adc_2rx/writeup.md` and `deck.yaml` (the Rev A layout, as par-13 and par-14):
   one section per question (power, routing A1 and A2, input), then the decisions left to the user
   (A1 or A2; U39 option) with the recommendation labelled as such, the firmware impact of each
   option (adc.vhd capture and pin constraints, read from the survey in `docs/directives/fnd-01.md`;
   the firmware repo is read only), and what par-16 will change. Add a `docs/board-changes.md` row
   for U8 on the 2-RX with status `proposed` and this analysis as its evidence.
6. `tests/test_par15_adc.py`: the report facts equal the step outputs (power, route and input
   json), the proposed pin map uses only free I/O balls of 3V3D banks and no ball twice, every
   routed run lists the nets it was asked to route, and the manifest has `adi-ad9238-datasheet`
   with a pinned hash.

## Acceptance
- The report gives, for today and the AD9238, the load and margin of U39, the 3V8 source, the 3V3D
  regulator and the 12 V input, and the junction temperature of U39 and U8, each traced to a
  datasheet page or a script.
- It gives, for A1 and A2 on the 2-RX board, nets routed of nets wanted, the longest net, the vias,
  the layers, and the new DRC violations of the scratch board, with figures of the routes.
- It states the termination, timing, impedance and keep-out rules with their sources, and whether
  each routed run meets them.
- It gives the input settling, common mode and dynamic range with the AD9238 and the chosen VCM
  bias, against the LTC2292.
- It lists the user's open decisions with options and a labelled recommendation, and nothing under
  `kicad/` or `kicad-1rx/` changed.

## Review
- Open `reports/16_adc_2rx_ppt.pdf`: the power table and U39 options; the A1 and A2 route figures,
  the routed counts and the DRC result; the rules table; the input results.
- Open the scratch board `analysis/16_adc_2rx/build/route/` in KiCad (a copy; nothing there is the
  design) to look at the routes for yourself.
- Decide A1 or A2 and the U39 option for par-16.

## Out of scope
- Any write to `kicad/` or `kicad-1rx/` (par-16 applies the schematic change; placement and routing
  of the real board stay the user's).
- The firmware change itself (`davidmhunt/fmcw3-ckflight-fw` is read only).
- The 1-RX board (it keeps the AD9237).
- RF-chain noise at the ADC pins (rf-01).

## Rules
- Never write `kicad/` or `kicad-1rx/`; the routing study works on a copy under
  `analysis/16_adc_2rx/build/`.
- Placements, pin maps and routes in this report are proposals; say so where they appear.
- Every datasheet number names its manifest id and PDF page; numbers read from a graph say so.

## Allowed commands
- `./run *`

## Log
