# par-15: 2-RX ADC change to the AD9238: power budget, A1/A2 routing study and input check, as a report
Status: done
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
     --manifest software/manifest.yaml`. Amended 2026-12-02 (the user chose option (a) of the step 3
     block): use v2.5.0's standalone Linux command-line build (bundled runtime, no system Java),
     pinned in `software/manifest.yaml` (`freerouting-cli-2.5.0-linux-x64`). Amended again
     2026-12-02 (the user: repeatable on any machine): install it in the `fmcw3-tools` image
     (`docker/Dockerfile`), downloaded at build from the manifest URL, checked against the manifest
     sha256 (the build fails on a mismatch), unpacked under `/opt/freerouting` and on PATH, as
     `docker/Dockerfile.sim` installs LTspice; a test checks that the Dockerfile's URL and sha256 equal
     the manifest entry. Rebuild the image and run the router with `./run --docker`; nothing is
     installed on the host. The DSN export and SES import may run natively. Update `MANUAL.md` and
     `docker/README.md` (repo rule).
     Amended a third time 2026-12-02: the v2.5.0 native CLI build crashes on this board (GraalVM
     "SerializationConstructorAccessor class not found" in BoardSnapshotManager; keep that log as the
     reason). Use `freerouting-2.5.0.jar` instead, pinned in `software/manifest.yaml` (URL and sha256)
     and checked at image build like the CLI entry, on OpenJDK 25 installed in `docker/Dockerfile`
     (apt, or the pinned Temurin 25 archive if the image's apt has none); still `./run --docker`,
     nothing on the host. Runtime (the user offered the machine's 20 cores): run A1, A2 and A2m at the
     same time, each with a Java heap of about 4 GB and the router's multi-thread setting (find the
     exact option with `--help`; about 4-6 threads per run); routing completion is what this study
     needs, so turn the post-route optimizer off or keep it to a few passes and say which. If a run
     has not finished after about 60 minutes, stop it and report the nets routed so far. KiCad's own `ExportSpecctraDSN`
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
   - Amended 2026-12-02 (the user: moving nearby parts, top or bottom side, is fine to make A2
     route): A1 keeps the placement above (today's board apart from U8 and its own parts; the user
     expects it to route without a layout change; say so if it does not). A2 and A2m are routed twice:
     (i) with the placement above, and (ii) with a flexible placement designed for routability. In
     (ii), inside the area from U30's east ball column to U45 (about x 143-172 mm, y 86-108 mm on
     the 2-RX), passives and other two- or three-pin parts may be moved, rotated or put on the bottom
     side, and their own tracks unlocked and re-routed. Fixed in (ii): every IC other than U8, the RF
     chain parts and nets (the mixer, LO and TX/RX RF paths), the U30 decoupling, the board outline
     and the planes. Each moved decoupling capacitor stays within 2 mm of the pin it serves; the
     input networks stay on U8's analog side and symmetric between channels. Design it for the
     routes: resistor-array order matching the bus and ball order to avoid crossings, arrays and
     decoupling on the bottom under or beside the LQFP where that frees escape room. Iterate (place,
     route, read the failures, adjust), time-boxed to about two hours for (ii). List every moved part
     (ref, from, to, side, rotation) as a proposal. Start from the calibration runs already on disk
     in `analysis/16_adc_2rx/build/route/try/` (v1-v5 logs): the autorouter pass is single-threaded,
     so speed comes from running the boards in parallel, not from threads; about 2,700 pre-existing
     violations (cramped scratch caps, zones exported as obstacle areas, upstream DRC) must be cleaned
     out of the scratch boards first where they are artifacts of this study.
   - For every net left unrouted, say why: blocked by real copper that stays, by the proposed
     placement, or by an export or setup artifact (zones as obstacles, pre-existing violations).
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

### 2026-12-02
Commits:
- 943e5fb par-15 step 1: AD9238 datasheet (Rev. D) pinned, AD9238BSTZ-65 watch row (JLC 57, DigiKey 40), IBIS model to user-fetch
- daa1e5f par-15 step 2: 2-RX power budget with the AD9238-65 at 40 MSPS (analysis/16_adc_2rx/power.py)
Notes:
Step 2 (power budget, analysis/16_adc_2rx/power.py, sim/power.json):
- AD9238-65 AVDD at 40 MSPS: 575 mW read from p.13 Fig. 26 (graph read, 600 dpi) = 191.7 mA; bound 698 mW / 3.0 V = 232.7 mA (p.4). The -65 grade keeps its 65 MSPS bias, so it draws far more than the LTC2292 (78 / 95 mA).
- U39 3V0 load: today 78.2 / 95.2 mA, AD9238 193.2 / 235.7 mA (typ / bound) against 250 mA (LP5907 p.4; ISC 250 mA min p.5): 94 % at the bound.
- U25 3V3D: 104.5 / 538.9 today, 106.8 / 524.4 with the AD9238 (DRVDD bound at 5 pF; 34.3 mA at 10 pF) against 2 A.
- U18 3V8: 483.9 / 1184.0 today, 601.2 / 1310.0 mA with the AD9238 against the 1.547 A DC mark; peak 1408 mA against 2118 mA.
- 12 V input (bucks with LMR51420 p.7 graph-read efficiency plus U21 /10V and R25/D3, which analysis 12 left out): 636 / 1075 mA today, 676 / 1122 mA with the AD9238, against FB11 4 A.
- Thermal: U39 Tj at 85 C ambient 100 C today, 122 C with the AD9238 at the bound (125 C limit). U8 AD9238 Tj 118 / 126 C at 85 C (54 C/W, 150 C limit); LTC2292 today 93 C.
- Input limit: the AD9238 logic inputs (CLK, OEB, PDWN, MUX_SELECT) are rated to AVDD + 0.3 V; the 3.3 V clock (U6) and FPGA lines exceed it by up to 0.126 V at AVDD 3.0 V (same as today's LTC2292, p.2); at AVDD 3.3 V the margin is +0.168 V.
- U39 options (all JLC Extended; no Basic or Preferred LDO fits): LP5907-3.0 keep, TLV75530 (Tj 129 C at 85 C, fails), RT9013-30, ME6211C30, LP5907-3.3 (104 % at the bound), TLV75533, RT9013-33. Recommendation in power.json: AVDD at 3.3 V from a 500 mA SOT-23-5 LDO (RT9013-33GB once its datasheet is on file, else TLV75533PDBVR); the choice is the user's.
- RT9013 and ME6211 datasheets could not be fetched (LCSC returns HTML, richtek.com 404): manifest entries are user-fetch (docs/user-fetch.md); their noise, PSRR and pinout are quoted from the JLC listing until then, and their theta-JA is unknown.
- For step 3: power.py reads sim/route.json key "cload_pf_per_output" (pF per data output) when it exists and recomputes the DRVDD bound; re-run power.py after step 3 writes it.
- For step 4: the VCM divider is budgeted as 1 k + 1 k from 3V0 (1.5 mA shared typ, 3.0 mA for one per channel bound); if step 4 picks other values or AVDD 3.3 V, re-run power.py.
Step 3 (routing study): stopped before routing, router choice left to the user.
- Freerouting's latest release at least two weeks old on 2026-12-02 is v2.5.0 (2026-10-05); v2.6.0 (2026-11-25) is too new. freerouting-2.5.0.jar sha256 f6f51bb02245e8e717f9359bd260cc9c5c0b1bc0acc8b7cb2cd5b8ffeb5de3c7, equal to GitHub's asset digest.
- It does not run on the system Java: UnsupportedClassVersionError, class file 69 (Java 25); OpenJDK 21.0.13 reads up to 65. v2.2.4, v2.3.0 and v2.4.1 are also class 69; the last release that runs on Java 21 is v2.1.0 (2025-04-12, class 65).
- v2.5.0 also ships freerouting-cli-2.5.0-linux-x64.tar.gz, a native x86-64 ELF that needs no Java; running it was refused by the permission check, so it is untested.
- The software/manifest.yaml entry was added and then reverted (nothing committed); add it again with fetch_sources.py --add once the user picks the router.
Verify: not run
Independent review: not recorded
Blocked: step 3: Which router should the par-15 routing study use? Freerouting v2.5.0, the latest release at least two weeks old, needs Java 25, and the system has OpenJDK 21. (a) Use v2.5.0's standalone Linux command-line program, which needs no Java. It would be pinned by sha256 in software/manifest.yaml and run through './run --native'. You would need to allow running it, since the permission check refused it before it was pinned. (b) Install OpenJDK 25 (a system change you make) and run freerouting-2.5.0.jar as the directive describes. (c) Use Freerouting v2.1.0 (2025-04-12), the last release that runs on the installed Java 21. It is older, against the 'latest release' rule. (d) Use the directive's fallback: the escape planner from reports/temp/adc_alt/routing.py, extended to whole nets. That is not a real router and gives weaker evidence for A2. My recommendation is (a). It keeps the release the directive asks for, is pinned by hash and changes nothing on the system. The only departure is 'system Java', which the directive gave as a convenience rather than a requirement. (b) is the choice that follows the directive to the letter, if you'd rather install Java 25.

### 2026-12-02
Unblocked: was blocked: step 3: Which router should the par-15 routing study use? Freerouting v2.5.0, the latest release at least two weeks old, needs Java 25, and the system has OpenJDK 21. (a) Use v2.5.0's standalone Linux command-line program, which needs no Java. It would be pinned by sha256 in software/manifest.yaml and run through './run --native'. You would need to allow running it, since the permission check refused it before it was pinned. (b) Install OpenJDK 25 (a system change you make) and run freerouting-2.5.0.jar as the directive describes. (c) Use Freerouting v2.1.0 (2025-04-12), the last release that runs on the installed Java 21. It is older, against the 'latest release' rule. (d) Use the directive's fallback: the escape planner from reports/temp/adc_alt/routing.py, extended to whole nets. That is not a real router and gives weaker evidence for A2. My recommendation is (a). It keeps the release the directive asks for, is pinned by hash and changes nothing on the system. The only departure is 'system Java', which the directive gave as a convenience rather than a requirement. (b) is the choice that follows the directive to the letter, if you'd rather install Java 25.

### 2026-12-02
Commits:
- 943e5fb par-15 step 1: AD9238 datasheet (Rev. D) pinned, AD9238BSTZ-65 watch row (JLC 57, DigiKey 40), IBIS model to user-fetch
- daa1e5f par-15 step 2: 2-RX power budget with the AD9238-65 at 40 MSPS (analysis/16_adc_2rx/power.py)
- 0427c85 par-15 step 3: A1/A2 routing study with Freerouting v2.5.0 (analysis/16_adc_2rx/route.py)
- 6e547b2 par-15 step 4: AD9238 input check on both 2-RX channels with a VCM divider per channel (analysis/16_adc_2rx/adc_input.py)
- 4f7392e par-15 step 5: 2-RX AD9238 report (writeup.md, deck.yaml, figures.py) and the U8 board-changes row
- 8a37130 par-15 step 6: tests/test_par15_adc.py (report facts equal step json, pin map on free 3V3D I/O, routed nets listed, manifest hash)
- 3ab2991 par-15: record sha256 of the user-saved RT9013 datasheet; drop its user-fetch row
- 9e46efb par-15 review fixes: flexible placement with existing parts moved, RT9013 datasheet used, PSRR, keep-out rule, citations
Notes:
Step 2 (power budget, analysis/16_adc_2rx/power.py, sim/power.json):
- AD9238-65 AVDD at 40 MSPS: 575 mW read from p.13 Fig. 26 (graph read, 600 dpi) = 191.7 mA; bound 698 mW / 3.0 V = 232.7 mA (p.4). The -65 grade keeps its 65 MSPS bias, so it draws far more than the LTC2292 (78 / 95 mA).
- U39 3V0 load: today 78.2 / 95.2 mA, AD9238 193.2 / 235.7 mA (typ / bound) against 250 mA (LP5907 p.4; ISC 250 mA min p.5): 94 % at the bound.
- U25 3V3D: 104.5 / 538.9 today, 106.8 / 524.4 with the AD9238 (DRVDD bound at 5 pF; 34.3 mA at 10 pF) against 2 A.
- U18 3V8: 483.9 / 1184.0 today, 601.2 / 1310.0 mA with the AD9238 against the 1.547 A DC mark; peak 1408 mA against 2118 mA.
- 12 V input (bucks with LMR51420 p.7 graph-read efficiency plus U21 /10V and R25/D3, which analysis 12 left out): 636 / 1075 mA today, 676 / 1122 mA with the AD9238, against FB11 4 A.
- Thermal: U39 Tj at 85 C ambient 100 C today, 122 C with the AD9238 at the bound (125 C limit). U8 AD9238 Tj 118 / 126 C at 85 C (54 C/W, 150 C limit); LTC2292 today 93 C.
- Input limit: the AD9238 logic inputs (CLK, OEB, PDWN, MUX_SELECT) are rated to AVDD + 0.3 V; the 3.3 V clock (U6) and FPGA lines exceed it by up to 0.126 V at AVDD 3.0 V (same as today's LTC2292, p.2); at AVDD 3.3 V the margin is +0.168 V.
- U39 options (all JLC Extended; no Basic or Preferred LDO fits): LP5907-3.0 keep, TLV75530 (Tj 129 C at 85 C, fails), RT9013-30, ME6211C30, LP5907-3.3 (104 % at the bound), TLV75533, RT9013-33. Recommendation in power.json: AVDD at 3.3 V from a 500 mA SOT-23-5 LDO (RT9013-33GB once its datasheet is on file, else TLV75533PDBVR); the choice is the user's.
- RT9013 and ME6211 datasheets could not be fetched (LCSC returns HTML, richtek.com 404): manifest entries are user-fetch (docs/user-fetch.md); their noise, PSRR and pinout are quoted from the JLC listing until then, and their theta-JA is unknown.
- For step 3: power.py reads sim/route.json key "cload_pf_per_output" (pF per data output) when it exists and recomputes the DRVDD bound; re-run power.py after step 3 writes it.
- For step 4: the VCM divider is budgeted as 1 k + 1 k from 3V0 (1.5 mA shared typ, 3.0 mA for one per channel bound); if step 4 picks other values or AVDD 3.3 V, re-run power.py.
Step 3 (routing study): stopped before routing, router choice left to the user.
- Freerouting's latest release at least two weeks old on 2026-12-02 is v2.5.0 (2026-10-05); v2.6.0 (2026-11-25) is too new. freerouting-2.5.0.jar sha256 f6f51bb02245e8e717f9359bd260cc9c5c0b1bc0acc8b7cb2cd5b8ffeb5de3c7, equal to GitHub's asset digest.
- It does not run on the system Java: UnsupportedClassVersionError, class file 69 (Java 25); OpenJDK 21.0.13 reads up to 65. v2.2.4, v2.3.0 and v2.4.1 are also class 69; the last release that runs on Java 21 is v2.1.0 (2025-04-12, class 65).
- v2.5.0 also ships freerouting-cli-2.5.0-linux-x64.tar.gz, a native x86-64 ELF that needs no Java; running it was refused by the permission check, so it is untested.
- The software/manifest.yaml entry was added and then reverted (nothing committed); add it again with fetch_sources.py --add once the user picks the router.
Step 2 re-dispatch after unblock (2026-12-02): step 2 was already committed in daa1e5f. Re-ran ./run uv run python analysis/16_adc_2rx/power.py: exit 0, sim/power.json byte-identical to the commit (git diff empty). No new commit. sim/route.json does not exist yet, so the DRVDD bound still uses 5 pF; re-run power.py after step 3.
Step 3 (routing study, analysis/16_adc_2rx/route.py, sim/route.json, sim/route_geom.json; all placements, pin maps and routes are proposals):
- Router: Freerouting v2.5.0 jar (manifest freerouting-2.5.0-jar) on OpenJDK 25 in fmcw3-tools, ./run --docker, autorouter only (optimizer and fan-out off), runs in parallel; each converged in 7-10 min (18-33 passes, stopped on no progress), well inside the 60 min cap. The native CLI build crashed (runs/par-15/freerouting-cli-2.5.0-crash.log).
- Setup artifacts found and removed before the final runs: 41 pour-only rule areas exported by KiCad as full keepouts (245 false router violations, blocked routing near U45); one-pin trimming of non-study nets (about 860 false violations); instead every non-study net goes into a class passed to --router.autorouter.ignore_net_classes (it has no effect on a class named kicad_default). The router log's unrouted count includes those ignored nets, so completion is read from kicad-cli DRC. Remaining router pre-existing warnings 733-740 are fixed-to-fixed (supply nets trimmed to the study pins, upstream /ADC2+ /ADC2- vias).
- Two more fixes from calibration: the bus and control nets (U30-U8 only) now lose their whole old route (box-cut stubs fenced the new routes off); supply pads get a deterministic fan-out via where one fits (22-25 per run), the rest go to the router. Fan-out vias use the netclass 0.46/0.254 via: the directive's 0.2 mm drill is under the board min_through_hole_diameter 0.2032 (DRC drill_out_of_range).
- Port A balls (A2, bank 35, VCCO 3V3D): F3 F4 E3 E5 D1 D3 D4 D5 C1 C3 C4 A2 (D0_A..D11_A); port B on today's L2...E2, OTR_A C2, OTR_B M1.
- A1 (placement as is, U8's own parts only, own array placement ARR_A1): 48/50 nets. Open: /fpga/ADC_OE1 (B2 to pin 59, 14.4 mm, blocked by the proposed placement) and GND (zone-to-zone pour gap, a setup artifact; kicad/ has none). So A1 routes all 12 data, OTR, clocks and MUX_SELECT without a layout change; OEB_A needs a manual route. Longest D11_A 28.3 mm, port A spread 19.1 mm / 140 ps; CLK_A 36.7, CLK_B 21.2, MUX_SELECT 33.7 mm, skew 86.8 ps < 100 ps (p.19) by chance, not matched; half-period valid window 8.3 ns. 46 signal vias, max 2 per output, 36 without a GND via within 1 mm.
- A2 as is: 68/73 (open /3V3D, /fpga/adc/3V0, /fpga/D7, /ADC1-, GND artifact). A2m as is: 66/71 (open /3V3D, /fpga/adc/3V0, REFHB, /ADC1-, GND). Longest A2 OTR_A 39.7 mm (A2m D10_A 27.3); clock skew 102 / 133 ps vs +-1 ns (p.17) met; valid window ~20.9 ns per edge.
- A2 flexible placement (ii), two iterations (~70 min of the 2 h box): iteration 1 (one port B array column at x 147.6, DRVDD caps under the body, OTR_B resistor on the bottom) was worse, A2f 63/73: the column left ~1 mm to the pad tips, too narrow for the north-face lines, and under the body there is no 3V3D pour. Iteration 2 (arrays as is, C1004 out of the bus corridor to under the body, C225 over the L6 3V3D strip): A2f 68/73, A2mf 66/71, same completion as (i) but shorter (longest 23.7 / 22.3 mm, port B spread 9.6 / 9.1 mm). No non-U8 part needed to move in either iteration (moved_parts empty); flex_changes lists C1004 and C225.
- Unrouted classification per gap is in route.json runs.*.unrouted_why. Recurring: AVDD (/fpga/adc/3V0) pins have no L3 AVDD pour under the body (the pour is a strip east and south of U8), so they need routed links; /3V3D gaps are the L6 3V3D pour split by new L6 routes under the BGA, plus DRVDD links; /ADC1- (channel B, north-east) has to run 13 mm down the crowded east strip to JP7. These are analog/supply side, common to every A2 run.
- New DRC errors 10-11 per run, same set everywhere: 1 clearance (a fan-out GND via vs C220 pad on L6, fanout() approximates pads by capsules), 8-9 track_dangling (router stubs and analog remnants), 1 via_dangling (/ADC_VCMA, left by the LTC2292 removal). Warnings: solder_mask_bridge 65-72 and lib_footprint_issues 29 new (new library footprints).
- Keep-outs: closest data net to /ADC_CLK 0.11-0.33 mm same layer (D0_B_R near the CLK_B route in A2 runs, D11 near MUX in A1); to the analog inputs 3.0-3.2 mm.
- Rules: termination 22 ohm arrays on every output, but the ADC-to-resistor length reaches 4.9 mm (A1) and 11-15 mm (A2 runs, OTR_A and some port A lines), not "at the ADC". Impedance (IPC-2141 from the board stackup): 0.127 mm L1/L6 54 ohm, L4 46 ohm; critical length at an assumed 1 ns edge (no IBIS on file) 29.7 mm L1/L6, 23.5 mm L4: A1's 28.3 mm and A2's 39.7 mm exceed it on L4, the A2 flex runs (22-24 mm) are at it.
- DRVDD load from the routed length: 14.08 pF per output (39.68 mm x 0.153 pF/mm L4 + 8 pF FPGA); power.py re-run: U25 3V3D bound 524.4 -> 555.5 mA (sim/power.json updated).
- For step 5: figures in analysis/16_adc_2rx/build/ (route_<run>_layers.png, route_pinmap.png, route_lengths.png); scratch boards build/route/<run>/fmcw3_<run>_routed.kicad_pcb.
- Unrelated pre-existing failure: tools/fetch_sources.py --check fails on richtek-rt9013-datasheet (no sha256, a step 2 user-fetch entry).
Step 4 (input check, analysis/16_adc_2rx/adc_input.py; sim/adc_input_sim.json raw LTspice, sim/adc_input.json derived; 44 LTspice runs):
- Both 2-RX channels in one netlist (ADC A <- RX2 via U45 A/B on /ADC_VCMB; ADC B <- RX1 via U45 C/D on /ADC_VCMA, the upstream cross), AD9238 load 7 pF per pin (p.4) with 5 pF switched (p.16 Fig. 32), both channels sampled on the same edge. Cases: today (LTC2292), ad9238 (divider per channel, the proposal), shared (one divider), ad9238_33 (AVDD 3.3 V).
- Cross-check: one channel of the two-channel model reproduces analysis 11 (today = today, ad9238 = rx1) to 0.001 LSB and 0.1 uV; 49 hand checks pass.
- VCM bias proposal: one 1 k / 1 k divider from 3V0 per channel on /ADC_VCMA and /ADC_VCMB, each keeping today's 2.2 uF + 100 nF + 100 nF (C216, C219, C63; C31, C30, C41). 3.0 mA on 3V0 (sim 3.01). Bias node 1.495 V, pin CM 1.545 V, inside 0.5 to 2.0 V (p.16). Shared divider: 1.49 / 1.54 V, 1.5 mA, same settling and noise; no coupling path in the model either way, so the choice is isolation against 1.5 mA and two 0402s.
- Step 3's scratch placement removed C63, C216, C219, C30, C31, C41 as LTC2292-only; they are U45's bias decoupling too, and the step 4 proposal keeps them. Step 5 / par-16 should not list them as removed.
- Settling in 12.5 ns at 1 MHz -1 dBFS: keep (best) 0.53 LSB total = linear (-0.0004 dB, 46 ps) + 0.041 LSB rest; reset (worst) 17.6 LSB total = linear (-0.083 dB, -149 ps) + 0.127 LSB rest; target 0.5 LSB on the rest (analysis 11 basis). Today 0.43 / 14.2 total, 0.033 / 0.109 rest. Ron 50 / 200 ohm: 17.9 / 18.8 LSB total (reset).
- Clipping (3x overdrive at 200 kHz): pins 0.041 to 3.049 V; margin to AVDD + 0.3 V 0.251 V nominal, 0.191 V at AVDD -2 %; at AVDD 3.3 V pins 0.19 to 3.20 V, margin 0.40 V. Today 0.046 to 3.054 V against the LTC2292 VDD + 0.3 V (p.2).
- Noise at the pins (U45 stage): 142.4 uV rms to 20 MHz, 67.4 uV in 1 MHz, the same in every case.
- SNR referral: both sheets define SNR relative to the signal (AD9238 p.15, LTC2292 p.15), so AD9238 70.3 dBc at -0.5 dBFS = 70.8 dBFS, LTC2292 71.4 dB at -1 dBFS = 72.4 dBFS. Analysis 11 and the temporary deck took 71.4 as dBFS (1 dB low for the LTC2292).
- Dynamic range: AD9238 69.08 dB (20 MHz) and 78.78 dB (1 MHz, after decimation by 20) against LTC2292 70.08 / 79.22 dB: loss 1.01 dB before and 0.44 dB after decimation. On analysis 11's reading of the LTC2292 the loss is 0.39 / 0.18 dB; the temporary deck's +0.18 dB is reproduced from its own inputs.
- SFDR: AD9238 86 dBc at -0.5 dBFS (p.5, 2.4 MHz) = 86.5 dBFS against LTC2292 90 dBFS (p.3, p.15 defines it to full scale): harmonic ghosts 3.5 dB higher. With a 1 ms chirp at 2 MSPS (N 2000, targets assumed) the per-bin floor is -108.8 dBFS, so the 2nd/3rd harmonic of a near-full-scale target sits 22.3 dB above it (LTC2292 19.2 dB), at 2x/3x its range, only for targets under 250 m (2nd) / 167 m (3rd) where the harmonic is still in the 1 MHz band.
- Crosstalk: -85 dB (AD9238 p.5) against -110 dB (LTC2292 p.3): both fall on the same beat frequency (the same scene), so they are a phase error, not a ghost: 0.0032 deg phase, 0.001 deg angle at broadside for lambda/2 spacing (assumed), 0.0021 deg at 60 deg. Negligible either way. SHARED_REF low (p.19, independent references, better isolation); its gain mismatch (+-0.05 % FSR, p.4) is a fixed error the angle calibration removes.
- power.py now reads the divider from sim/adc_input.json (vcm_bias): U39 typ 193.2 -> 194.7 mA (+1.5 mA, two dividers), bound unchanged 235.7 mA; sim/power.json re-run.
- Figure for step 5: analysis/16_adc_2rx/build/adc_input_settling_noise.png (adc_input.py --figures).
- Sim stage note: starting several LTspice runs at once on a cold wine prefix fails ("no raw file", wineserver race); the script runs the first job alone, then the rest in parallel (PAR15_SIM_JOBS, default 6).
Verify: Verify passed: ./run tools/build_report.py analysis/16_adc_2rx --check && ./run uv run pytest tests/test_par15_adc.py tests/test_manual.py -q && ./run tools/fetch_sources.py --check
Independent review: not recorded
Blocked: review gaps remain: analysis/16_adc_2rx/writeup.md:78 (New DRC bullet); scratch boards build/route/a2f, a2mf: This bullet misreports the new DRC violations of the flexible-placement runs and hides three real shorts. It reads '11 to 10 new errors per run, the same set everywhere (a fan-out via against a C220 pad, router stubs, one dangling /ADC_VCMA via ...) and 65 to 72 new solder-mask-bridge warnings'. The flexible runs (iteration 3, the placement the report proposes) have 13 new errors, including 3 error:shorting_items, and 83 / 79 solder-mask bridges. The shorts come from the iteration-3 move itself. R97's pad 2 (/ADC2+) lands on the leftover /ADC_VCMA track, and R98's pad 1 (Net-(U8-AINB-)) lands on the leftover 3.63 mm /ADC1- stub. Both stubs are dangling tracks left by the LTC2292 removal. Step 3 says artifacts of the study must be cleaned out of the scratch boards first. Here they were not, and the proposed placement sits on them without the report saying so.; analysis/16_adc_2rx/writeup.md:10, 77; analysis/16_adc_2rx/figures.py:237-239 (rules.csv Clock skew row): Some prose and one table cell are out of step with the data. (a) Lines 10 and 77 say every A2 run leaves 'one analog input or reference line' open. A2 flexible leaves two (/ADC2+ and REFLB), and so does A2m as is (/ADC1- and REFHB). (b) The rules row's 'A2 (as is / flexible)' column gives skew as '102 to 133 ps', taken only from a2 and a2m. The flexible runs are 141.3 and 141.6 ps. The +-1 ns verdict still holds, but the stated range does not cover the runs the column names.; reports/16_adc_2rx.pdf, reports/16_adc_2rx_ppt.pdf, analysis/16_adc_2rx/build/writeup.expanded.md: The built report the Review section sends the user to was not rebuilt after the review-fix commit. It still shows the text the first review flagged: 'two passive moves ... no other part moved', 'A2m with the flexible placement is the only run that routed every data net (66 of 71)', 'RT9013 ... could not be fetched', no PSRR column, keep-out source 'study', and the old flexible results 68/73 with DA3 open and 66/71. The Verify '--check' rebuilt only the CSVs and facts, not the PDFs.

### 2026-12-02
Unblocked: was blocked: review gaps remain: analysis/16_adc_2rx/writeup.md:78 (New DRC bullet); scratch boards build/route/a2f, a2mf: This bullet misreports the new DRC violations of the flexible-placement runs and hides three real shorts. It reads '11 to 10 new errors per run, the same set everywhere (a fan-out via against a C220 pad, router stubs, one dangling /ADC_VCMA via ...) and 65 to 72 new solder-mask-bridge warnings'. The flexible runs (iteration 3, the placement the report proposes) have 13 new errors, including 3 error:shorting_items, and 83 / 79 solder-mask bridges. The shorts come from the iteration-3 move itself. R97's pad 2 (/ADC2+) lands on the leftover /ADC_VCMA track, and R98's pad 1 (Net-(U8-AINB-)) lands on the leftover 3.63 mm /ADC1- stub. Both stubs are dangling tracks left by the LTC2292 removal. Step 3 says artifacts of the study must be cleaned out of the scratch boards first. Here they were not, and the proposed placement sits on them without the report saying so.; analysis/16_adc_2rx/writeup.md:10, 77; analysis/16_adc_2rx/figures.py:237-239 (rules.csv Clock skew row): Some prose and one table cell are out of step with the data. (a) Lines 10 and 77 say every A2 run leaves 'one analog input or reference line' open. A2 flexible leaves two (/ADC2+ and REFLB), and so does A2m as is (/ADC1- and REFHB). (b) The rules row's 'A2 (as is / flexible)' column gives skew as '102 to 133 ps', taken only from a2 and a2m. The flexible runs are 141.3 and 141.6 ps. The +-1 ns verdict still holds, but the stated range does not cover the runs the column names.; reports/16_adc_2rx.pdf, reports/16_adc_2rx_ppt.pdf, analysis/16_adc_2rx/build/writeup.expanded.md: The built report the Review section sends the user to was not rebuilt after the review-fix commit. It still shows the text the first review flagged: 'two passive moves ... no other part moved', 'A2m with the flexible placement is the only run that routed every data net (66 of 71)', 'RT9013 ... could not be fetched', no PSRR column, keep-out source 'study', and the old flexible results 68/73 with DA3 open and 66/71. The Verify '--check' rebuilt only the CSVs and facts, not the PDFs.

### 2026-12-02
Commits:
- 943e5fb par-15 step 1: AD9238 datasheet (Rev. D) pinned, AD9238BSTZ-65 watch row (JLC 57, DigiKey 40), IBIS model to user-fetch
- daa1e5f par-15 step 2: 2-RX power budget with the AD9238-65 at 40 MSPS (analysis/16_adc_2rx/power.py)
- 0427c85 par-15 step 3: A1/A2 routing study with Freerouting v2.5.0 (analysis/16_adc_2rx/route.py)
- 6e547b2 par-15 step 4: AD9238 input check on both 2-RX channels with a VCM divider per channel (analysis/16_adc_2rx/adc_input.py)
- 4f7392e par-15 step 5: 2-RX AD9238 report (writeup.md, deck.yaml, figures.py) and the U8 board-changes row
- 8a37130 par-15 step 6: tests/test_par15_adc.py (report facts equal step json, pin map on free 3V3D I/O, routed nets listed, manifest hash)
- 3ab2991 par-15: record sha256 of the user-saved RT9013 datasheet; drop its user-fetch row
- 9e46efb par-15 review fixes: flexible placement with existing parts moved, RT9013 datasheet used, PSRR, keep-out rule, citations
- a85c977 par-15: remove dangling LTC2292/moved-part copper from the scratch boards before routing; rerun all five runs
- 253cb12 par-15: report, deck, figures and tests rewritten from the cleaned reruns
- e4d6bf8 par-15: mask bridges and library warnings as totals, scratch fp-lib-table, strict 100 ps rule, vias without GND per run
Notes:
Step 2 (power budget, analysis/16_adc_2rx/power.py, sim/power.json):
- AD9238-65 AVDD at 40 MSPS: 575 mW read from p.13 Fig. 26 (graph read, 600 dpi) = 191.7 mA; bound 698 mW / 3.0 V = 232.7 mA (p.4). The -65 grade keeps its 65 MSPS bias, so it draws far more than the LTC2292 (78 / 95 mA).
- U39 3V0 load: today 78.2 / 95.2 mA, AD9238 193.2 / 235.7 mA (typ / bound) against 250 mA (LP5907 p.4; ISC 250 mA min p.5): 94 % at the bound.
- U25 3V3D: 104.5 / 538.9 today, 106.8 / 524.4 with the AD9238 (DRVDD bound at 5 pF; 34.3 mA at 10 pF) against 2 A.
- U18 3V8: 483.9 / 1184.0 today, 601.2 / 1310.0 mA with the AD9238 against the 1.547 A DC mark; peak 1408 mA against 2118 mA.
- 12 V input (bucks with LMR51420 p.7 graph-read efficiency plus U21 /10V and R25/D3, which analysis 12 left out): 636 / 1075 mA today, 676 / 1122 mA with the AD9238, against FB11 4 A.
- Thermal: U39 Tj at 85 C ambient 100 C today, 122 C with the AD9238 at the bound (125 C limit). U8 AD9238 Tj 118 / 126 C at 85 C (54 C/W, 150 C limit); LTC2292 today 93 C.
- Input limit: the AD9238 logic inputs (CLK, OEB, PDWN, MUX_SELECT) are rated to AVDD + 0.3 V; the 3.3 V clock (U6) and FPGA lines exceed it by up to 0.126 V at AVDD 3.0 V (same as today's LTC2292, p.2); at AVDD 3.3 V the margin is +0.168 V.
- U39 options (all JLC Extended; no Basic or Preferred LDO fits): LP5907-3.0 keep, TLV75530 (Tj 129 C at 85 C, fails), RT9013-30, ME6211C30, LP5907-3.3 (104 % at the bound), TLV75533, RT9013-33. Recommendation in power.json: AVDD at 3.3 V from a 500 mA SOT-23-5 LDO (RT9013-33GB once its datasheet is on file, else TLV75533PDBVR); the choice is the user's.
- RT9013 and ME6211 datasheets could not be fetched (LCSC returns HTML, richtek.com 404): manifest entries are user-fetch (docs/user-fetch.md); their noise, PSRR and pinout are quoted from the JLC listing until then, and their theta-JA is unknown.
- For step 3: power.py reads sim/route.json key "cload_pf_per_output" (pF per data output) when it exists and recomputes the DRVDD bound; re-run power.py after step 3 writes it.
- For step 4: the VCM divider is budgeted as 1 k + 1 k from 3V0 (1.5 mA shared typ, 3.0 mA for one per channel bound); if step 4 picks other values or AVDD 3.3 V, re-run power.py.
Step 3 (routing study): stopped before routing, router choice left to the user.
- Freerouting's latest release at least two weeks old on 2026-12-02 is v2.5.0 (2026-10-05); v2.6.0 (2026-11-25) is too new. freerouting-2.5.0.jar sha256 f6f51bb02245e8e717f9359bd260cc9c5c0b1bc0acc8b7cb2cd5b8ffeb5de3c7, equal to GitHub's asset digest.
- It does not run on the system Java: UnsupportedClassVersionError, class file 69 (Java 25); OpenJDK 21.0.13 reads up to 65. v2.2.4, v2.3.0 and v2.4.1 are also class 69; the last release that runs on Java 21 is v2.1.0 (2025-04-12, class 65).
- v2.5.0 also ships freerouting-cli-2.5.0-linux-x64.tar.gz, a native x86-64 ELF that needs no Java; running it was refused by the permission check, so it is untested.
- The software/manifest.yaml entry was added and then reverted (nothing committed); add it again with fetch_sources.py --add once the user picks the router.
Step 2 re-dispatch after unblock (2026-12-02): step 2 was already committed in daa1e5f. Re-ran ./run uv run python analysis/16_adc_2rx/power.py: exit 0, sim/power.json byte-identical to the commit (git diff empty). No new commit. sim/route.json does not exist yet, so the DRVDD bound still uses 5 pF; re-run power.py after step 3.
Step 3 (routing study, analysis/16_adc_2rx/route.py, sim/route.json, sim/route_geom.json; all placements, pin maps and routes are proposals):
- Router: Freerouting v2.5.0 jar (manifest freerouting-2.5.0-jar) on OpenJDK 25 in fmcw3-tools, ./run --docker, autorouter only (optimizer and fan-out off), runs in parallel; each converged in 7-10 min (18-33 passes, stopped on no progress), well inside the 60 min cap. The native CLI build crashed (runs/par-15/freerouting-cli-2.5.0-crash.log).
- Setup artifacts found and removed before the final runs: 41 pour-only rule areas exported by KiCad as full keepouts (245 false router violations, blocked routing near U45); one-pin trimming of non-study nets (about 860 false violations); instead every non-study net goes into a class passed to --router.autorouter.ignore_net_classes (it has no effect on a class named kicad_default). The router log's unrouted count includes those ignored nets, so completion is read from kicad-cli DRC. Remaining router pre-existing warnings 733-740 are fixed-to-fixed (supply nets trimmed to the study pins, upstream /ADC2+ /ADC2- vias).
- Two more fixes from calibration: the bus and control nets (U30-U8 only) now lose their whole old route (box-cut stubs fenced the new routes off); supply pads get a deterministic fan-out via where one fits (22-25 per run), the rest go to the router. Fan-out vias use the netclass 0.46/0.254 via: the directive's 0.2 mm drill is under the board min_through_hole_diameter 0.2032 (DRC drill_out_of_range).
- Port A balls (A2, bank 35, VCCO 3V3D): F3 F4 E3 E5 D1 D3 D4 D5 C1 C3 C4 A2 (D0_A..D11_A); port B on today's L2...E2, OTR_A C2, OTR_B M1.
- A1 (placement as is, U8's own parts only, own array placement ARR_A1): 48/50 nets. Open: /fpga/ADC_OE1 (B2 to pin 59, 14.4 mm, blocked by the proposed placement) and GND (zone-to-zone pour gap, a setup artifact; kicad/ has none). So A1 routes all 12 data, OTR, clocks and MUX_SELECT without a layout change; OEB_A needs a manual route. Longest D11_A 28.3 mm, port A spread 19.1 mm / 140 ps; CLK_A 36.7, CLK_B 21.2, MUX_SELECT 33.7 mm, skew 86.8 ps < 100 ps (p.19) by chance, not matched; half-period valid window 8.3 ns. 46 signal vias, max 2 per output, 36 without a GND via within 1 mm.
- A2 as is: 68/73 (open /3V3D, /fpga/adc/3V0, /fpga/D7, /ADC1-, GND artifact). A2m as is: 66/71 (open /3V3D, /fpga/adc/3V0, REFHB, /ADC1-, GND). Longest A2 OTR_A 39.7 mm (A2m D10_A 27.3); clock skew 102 / 133 ps vs +-1 ns (p.17) met; valid window ~20.9 ns per edge.
- A2 flexible placement (ii), two iterations (~70 min of the 2 h box): iteration 1 (one port B array column at x 147.6, DRVDD caps under the body, OTR_B resistor on the bottom) was worse, A2f 63/73: the column left ~1 mm to the pad tips, too narrow for the north-face lines, and under the body there is no 3V3D pour. Iteration 2 (arrays as is, C1004 out of the bus corridor to under the body, C225 over the L6 3V3D strip): A2f 68/73, A2mf 66/71, same completion as (i) but shorter (longest 23.7 / 22.3 mm, port B spread 9.6 / 9.1 mm). No non-U8 part needed to move in either iteration (moved_parts empty); flex_changes lists C1004 and C225.
- Unrouted classification per gap is in route.json runs.*.unrouted_why. Recurring: AVDD (/fpga/adc/3V0) pins have no L3 AVDD pour under the body (the pour is a strip east and south of U8), so they need routed links; /3V3D gaps are the L6 3V3D pour split by new L6 routes under the BGA, plus DRVDD links; /ADC1- (channel B, north-east) has to run 13 mm down the crowded east strip to JP7. These are analog/supply side, common to every A2 run.
- New DRC errors 10-11 per run, same set everywhere: 1 clearance (a fan-out GND via vs C220 pad on L6, fanout() approximates pads by capsules), 8-9 track_dangling (router stubs and analog remnants), 1 via_dangling (/ADC_VCMA, left by the LTC2292 removal). Warnings: solder_mask_bridge 65-72 and lib_footprint_issues 29 new (new library footprints).
- Keep-outs: closest data net to /ADC_CLK 0.11-0.33 mm same layer (D0_B_R near the CLK_B route in A2 runs, D11 near MUX in A1); to the analog inputs 3.0-3.2 mm.
- Rules: termination 22 ohm arrays on every output, but the ADC-to-resistor length reaches 4.9 mm (A1) and 11-15 mm (A2 runs, OTR_A and some port A lines), not "at the ADC". Impedance (IPC-2141 from the board stackup): 0.127 mm L1/L6 54 ohm, L4 46 ohm; critical length at an assumed 1 ns edge (no IBIS on file) 29.7 mm L1/L6, 23.5 mm L4: A1's 28.3 mm and A2's 39.7 mm exceed it on L4, the A2 flex runs (22-24 mm) are at it.
- DRVDD load from the routed length: 14.08 pF per output (39.68 mm x 0.153 pF/mm L4 + 8 pF FPGA); power.py re-run: U25 3V3D bound 524.4 -> 555.5 mA (sim/power.json updated).
- For step 5: figures in analysis/16_adc_2rx/build/ (route_<run>_layers.png, route_pinmap.png, route_lengths.png); scratch boards build/route/<run>/fmcw3_<run>_routed.kicad_pcb.
- Unrelated pre-existing failure: tools/fetch_sources.py --check fails on richtek-rt9013-datasheet (no sha256, a step 2 user-fetch entry).
Step 4 (input check, analysis/16_adc_2rx/adc_input.py; sim/adc_input_sim.json raw LTspice, sim/adc_input.json derived; 44 LTspice runs):
- Both 2-RX channels in one netlist (ADC A <- RX2 via U45 A/B on /ADC_VCMB; ADC B <- RX1 via U45 C/D on /ADC_VCMA, the upstream cross), AD9238 load 7 pF per pin (p.4) with 5 pF switched (p.16 Fig. 32), both channels sampled on the same edge. Cases: today (LTC2292), ad9238 (divider per channel, the proposal), shared (one divider), ad9238_33 (AVDD 3.3 V).
- Cross-check: one channel of the two-channel model reproduces analysis 11 (today = today, ad9238 = rx1) to 0.001 LSB and 0.1 uV; 49 hand checks pass.
- VCM bias proposal: one 1 k / 1 k divider from 3V0 per channel on /ADC_VCMA and /ADC_VCMB, each keeping today's 2.2 uF + 100 nF + 100 nF (C216, C219, C63; C31, C30, C41). 3.0 mA on 3V0 (sim 3.01). Bias node 1.495 V, pin CM 1.545 V, inside 0.5 to 2.0 V (p.16). Shared divider: 1.49 / 1.54 V, 1.5 mA, same settling and noise; no coupling path in the model either way, so the choice is isolation against 1.5 mA and two 0402s.
- Step 3's scratch placement removed C63, C216, C219, C30, C31, C41 as LTC2292-only; they are U45's bias decoupling too, and the step 4 proposal keeps them. Step 5 / par-16 should not list them as removed.
- Settling in 12.5 ns at 1 MHz -1 dBFS: keep (best) 0.53 LSB total = linear (-0.0004 dB, 46 ps) + 0.041 LSB rest; reset (worst) 17.6 LSB total = linear (-0.083 dB, -149 ps) + 0.127 LSB rest; target 0.5 LSB on the rest (analysis 11 basis). Today 0.43 / 14.2 total, 0.033 / 0.109 rest. Ron 50 / 200 ohm: 17.9 / 18.8 LSB total (reset).
- Clipping (3x overdrive at 200 kHz): pins 0.041 to 3.049 V; margin to AVDD + 0.3 V 0.251 V nominal, 0.191 V at AVDD -2 %; at AVDD 3.3 V pins 0.19 to 3.20 V, margin 0.40 V. Today 0.046 to 3.054 V against the LTC2292 VDD + 0.3 V (p.2).
- Noise at the pins (U45 stage): 142.4 uV rms to 20 MHz, 67.4 uV in 1 MHz, the same in every case.
- SNR referral: both sheets define SNR relative to the signal (AD9238 p.15, LTC2292 p.15), so AD9238 70.3 dBc at -0.5 dBFS = 70.8 dBFS, LTC2292 71.4 dB at -1 dBFS = 72.4 dBFS. Analysis 11 and the temporary deck took 71.4 as dBFS (1 dB low for the LTC2292).
- Dynamic range: AD9238 69.08 dB (20 MHz) and 78.78 dB (1 MHz, after decimation by 20) against LTC2292 70.08 / 79.22 dB: loss 1.01 dB before and 0.44 dB after decimation. On analysis 11's reading of the LTC2292 the loss is 0.39 / 0.18 dB; the temporary deck's +0.18 dB is reproduced from its own inputs.
- SFDR: AD9238 86 dBc at -0.5 dBFS (p.5, 2.4 MHz) = 86.5 dBFS against LTC2292 90 dBFS (p.3, p.15 defines it to full scale): harmonic ghosts 3.5 dB higher. With a 1 ms chirp at 2 MSPS (N 2000, targets assumed) the per-bin floor is -108.8 dBFS, so the 2nd/3rd harmonic of a near-full-scale target sits 22.3 dB above it (LTC2292 19.2 dB), at 2x/3x its range, only for targets under 250 m (2nd) / 167 m (3rd) where the harmonic is still in the 1 MHz band.
- Crosstalk: -85 dB (AD9238 p.5) against -110 dB (LTC2292 p.3): both fall on the same beat frequency (the same scene), so they are a phase error, not a ghost: 0.0032 deg phase, 0.001 deg angle at broadside for lambda/2 spacing (assumed), 0.0021 deg at 60 deg. Negligible either way. SHARED_REF low (p.19, independent references, better isolation); its gain mismatch (+-0.05 % FSR, p.4) is a fixed error the angle calibration removes.
- power.py now reads the divider from sim/adc_input.json (vcm_bias): U39 typ 193.2 -> 194.7 mA (+1.5 mA, two dividers), bound unchanged 235.7 mA; sim/power.json re-run.
- Figure for step 5: analysis/16_adc_2rx/build/adc_input_settling_noise.png (adc_input.py --figures).
- Sim stage note: starting several LTspice runs at once on a cold wine prefix fails ("no raw file", wineserver race); the script runs the first job alone, then the rest in parallel (PAR15_SIM_JOBS, default 6).
Verify: pass: build_report --check ok (23 slides); pytest test_par15_adc + test_manual 26 passed; fetch_sources --check ok
Independent review: PASS (independent re-review after e4d6bf8): DRC errors, shorts (0 new), open nets, ranges, strict 100 ps rule and the rebuilt report all checked against the data; earlier gaps closed

Accepted by user: 2026-12-02
