---
title: "2-RX ADC change to the AD9238BSTZ-65: power budget, A1 and A2 routing study, input check"
---

# 1. Question and result

The 2-RX board's U8 (LTC2292) has no JLC stock. The JLC-stocked AD9238BSTZ-65 (C514277, dual 12-bit, LQFP-64; `adi-ad9238-datasheet`, Rev. D) could replace it either multiplexed on today's 12-bit bus (**A1**) or with both output ports on separate buses (**A2**). This report answers three questions on the real 2-RX board with the repo's methods. Nothing under `kicad/` or `kicad-1rx/` was written; the routing study works on copies under `analysis/16_adc_2rx/build/`. **Every placement, pin map and route in this report is a proposal**; placement and routing of the real board are yours.

- **Power.** The AD9238-65 keeps its 65 MSPS bias, so it draws far more than the LTC2292: AVDD {{fact:ad_avdd_typ}} mA typical at 40 MSPS (read from a graph) and {{fact:ad_avdd_bound}} mA at the datasheet bound. U39 (LP5907-3.0, 250 mA) goes from {{fact:p_today_max_U39_ma}} mA today to {{fact:p_ad9238_typ_U39_ma}} mA typical and {{fact:p_ad9238_max_U39_ma}} mA at the bound ({{fact:p_ad9238_max_U39_pct}} %). Its junction reaches {{fact:u39_tj85_ad}} C at 85 C ambient against the 125 C limit. U8 reaches {{fact:u8_tj85_ad}} C at 85 C against 150 C. The 3V8, 3V3D and 12 V inputs all stay inside their ratings.
- **Routing.** Every run was routed on scratch boards from which the copper the LTC2292 removal left dangling had been removed first (section 3). A1 routes {{fact:r_a1_routed}} of {{fact:r_a1_wanted}} nets on today's placement with no layout change; the open item is {{fact:r_a1_open}} (a supply link) besides a GND artifact of the scratch copy, and its clock skew is {{fact:r_a1_skew}} ps against the 100 ps limit ({{fact:rep_a1_skew}} ps in two samples; the three clock branches are not length-matched). A2 routes {{fact:r_a2_routed}} of {{fact:r_a2_wanted}} as is, A2m {{fact:r_a2m_routed}} of {{fact:r_a2m_wanted}}, and with the flexible placement A2 {{fact:r_a2f_routed}} of {{fact:r_a2f_wanted}} and A2m {{fact:r_a2mf_routed}} of {{fact:r_a2mf_wanted}}. No A2 run completes every net. Every data net routed in {{fact:runs_all_data}} (A2m shares OEB and PDWN). Open besides the supply links and the GND artifact: A2 {{fact:r_a2_open_other}}; A2m {{fact:r_a2m_open_other}}; A2 flexible {{fact:r_a2f_open_other}}; A2m flexible {{fact:r_a2mf_open_other}} (section 3). Freerouting is not deterministic: a second sample on identical input differed by up to {{fact:rep_max_diff}} nets (A2: {{fact:rep_a2}}), so a single run is a sample, not a limit.
- **Input.** The U45 stage drives the AD9238 inputs, on both channels, with {{fact:in_nonlin_ad}} LSB of non-linear settling error in half a 40 MHz period (today {{fact:in_nonlin_today}}), common mode {{fact:in_cm}} V (0.5 to 2.0 V allowed) and {{fact:in_clip_margin}} V of clip margin. Dynamic range is {{fact:dr_loss_nyq}} dB below the LTC2292 to 20 MHz and {{fact:dr_loss_band}} dB after decimation by 20.
- **Open for you:** A1 or A2, and the U39 option (section 5). Both come with a recommendation, labelled as one.

# 2. Power

Method: `analysis/12_rail_loads` (consumers, currents, loads) with a 2-RX variant in which U8 is the AD9238-65 at 40 MSPS and the VCM bias dividers are on 3V0 (`power.py`, `sim/power.json`).

- **AVDD** (3V0): {{fact:ad_fig26}} mW at 40 MSPS read from `adi-ad9238-datasheet` p.13 Fig. 26 (read from a graph, +-5 mW), so {{fact:ad_avdd_typ}} mA; the bound is the p.4 maximum, {{fact:ad_avdd_bound}} mA.
- **DRVDD** (3V3D): p.4 and the p.18 formula CLOAD x f x N with the routed load of step 3, {{fact:cload_pf}} pF per output (the longest routed output of the five runs, {{fact:cload_run}}; 8 pF of it the FPGA input); {{fact:drvdd_10pf}} mA at 10 pF.
- **VCM bias**: two 1 k / 1 k dividers from 3V0, {{fact:vcm_ma}} mA.

{{table:power_rails.csv}}

U39 ratings: `ti-lp5907-datasheet` p.4 (250 mA operating) and p.5 (current limit 250 mA minimum). The 3V8 inductor mark is 2/3 of Irms (`coilank-aps1040m330a-datasheet` p.6); its peak is {{fact:p_u18_peak}} mA against {{fact:p_u18_peak_lim}} mA ({{fact:p_u18_peak_today}} mA today). The 12 V input passes FB11 (`tdk-mpz2012s101a-datasheet` p.1, 4 A) at {{fact:p_ad9238_max_12V_pct}} % at the bound.

**Temperatures.**

{{table:thermal.csv}}

U39 is the limiting part: with the LP5907-3.0 its junction is {{fact:u39_tj85_ad}} C at 85 C ambient at the bound (today {{fact:u39_tj85_today}} C), {{fact:u39_tj25_ad}} C at 25 C. Its limits (125 C, 250 mA) hold at the bound with {{fact:p_ad9238_max_U39_margin}} mA of load margin and little junction margin.

**Logic input limit.** The AD9238 CLK, OEB, PDWN and MUX_SELECT inputs are rated to AVDD + 0.3 V (p.7). The 3.3 V clock and FPGA lines exceed that by up to {{fact:lim_3v0_excess}} V at AVDD 3.0 V (the LTC2292 has the same limit today, `adi-ltc2293-2292-2291-datasheet` p.2); at AVDD 3.3 V the margin is {{fact:lim_3v3_margin}} V.

**U39 options** (JLC stock first; no Basic or Preferred LDO fits, so all are Extended):

{{table:u39_options.csv}}

The TLV75530 fails the junction limit in its JEDEC package; the LP5907-3.3 passes the input limit but runs at {{fact:lp3v3_pct}} % of its rating at the bound; an AVDD of 3.3 V raises U8 to {{fact:u8_tj85_ad33}} C at 85 C (150 C limit). The RT9013 datasheet (`richtek-rt9013-datasheet`, DS9013-10, saved by you and pinned) is now on file and was read for this table: the SOT-23-5 pinout is VIN 1, GND 2, EN 3, NC 4, VOUT 5 (p.2), the same as the LP5907's, so it fits the U39 pads (pin 4 is NC, not a bypass pin; EN is CMOS and must not float, and U39 pin 3 is tied to 3V8); theta-JA is 250 C/W for the SOT-23-5 (p.3), which gives the Tj column; the noise is 30 uVrms at 1.5 V out, 1 uF, no load, with no bandwidth and no 3.0 V or 3.3 V figure (p.3), so it is not comparable with the LP5907's 6.5 uVrms in 10 Hz to 100 kHz; the PSRR is 50 dB at 10 kHz and 100 mA (p.4), the other points of its row read from the p.7 graph. The ME6211 datasheet is still a user-fetch (`docs/user-fetch.md`): its noise and PSRR come from the JLC listing and its theta-JA is unknown. **PSRR and noise compared with the LP5907:** every alternative is worse. The RT9013 has 4.6 times the LP5907's noise figure (different test conditions) and 15 to 40 dB less rejection from 100 Hz to 100 kHz; the TLV755xx 11 times the noise figure (also at a different, 1.2 V, condition) and 30 dB (1 kHz) to 14 dB (100 kHz) less rejection. What that does to the AD9238's AVDD-borne noise is not simulated (no supply-rejection model of the ADC is on file), so the noise cost of leaving the LP5907 is an open point for you, with the LP5907-3.3 as the quiet 3.3 V option.

The 12 V input figure uses the LMR51420 efficiency read from its graphs (`ti-lmr51420-datasheet` p.7, FPWM, VIN 12 V: Fig. 7-1, 3.3 V out at 500 kHz, for the 3V8 typical case; Fig. 7-3, 3.3 V out at 1.1 MHz, for the bound; Fig. 7-2, 5 V out at 1.1 MHz, for the 5V6 rail; no 1 V or 3.8 V curve exists, so the 1V0 rail uses the 3.3 V loss at the same current, an estimate). The U25 rating of 2000 mA is `st-ld39200-datasheet` p.1.

**Recommendation (labelled; the choice is yours):** {{fact:recommendation_power}}

# 3. Routing

Method: `route.py`. A scratch copy of the 2-RX board holds a proposed LQFP-64 at U8's centre (180 degrees, analog side toward U45), the input networks, reference caps, six 22 ohm resistor arrays and the decoupling. Every existing route is locked. Freerouting v2.5.0 (jar, OpenJDK 25 in the `fmcw3-tools` image, `./run --docker`) routed the changed nets with the optimizer off, one run per option in parallel; each stopped on no progress after {{fact:router_passes_min}} to {{fact:router_passes_max}} passes (at most {{fact:router_max_min}} minutes of routing passes). The native CLI build crashed on this board (`runs/par-15/freerouting-cli-2.5.0-crash.log`). A2 and A2m were routed twice: with the placement as is, and with a flexible placement for routability (iteration 3 of the six below: {{fact:flex_n_moved}} parts moved, {{fact:flex_n_existing}} of them existing board parts). Freerouting is not deterministic: every run was routed twice on identical input and the samples differ (below), so one run is a sample, not a limit.

**Scratch boards cleaned first.** Removing the LTC2292 and moving the input networks leaves copper that ends on nothing. Before routing, `route.py` (`prune_dangling`) removes it from every scratch board, for all five runs: {{fact:dang_tracks}} tracks ({{fact:dang_mm}} mm) and {{fact:dang_vias}} vias that touch no pad, track, via or pour of their net, on {{fact:dang_nets}}. The set is the same in all five runs (checked), so A1, A2, A2m and both flexible runs sit on the same basis, and all five were rerun on it. The earlier version of this report was routed on boards that still had these leftovers: the flexible placement put R97 pad 2 (/ADC2+) on the leftover /ADC_VCMA track and R98 pad 1 on the 3.63 mm /ADC1- stub, which gave three DRC shorts and 13 new errors in each flexible run (the route.json of commit 9e46efb). With the leftovers removed there are {{fact:shorts_total}} shorts in the five runs. The iterations 1, 2 and 4 to 6 below were routed before the cleanup and were not rerun; only iteration 3, the placement in use, was.

Pin map (proposal): port B on today's balls (L2 ... E2, OTR_A C2, OTR_B M1), port A on free bank-35 I/O (VCCO 3V3D, package file `datasheets/files/amd/xc7a100tftg256pkg.txt`): {{fact:port_a_balls}}. In A2m OEB_A/OEB_B share B2 and PDWN_A/PDWN_B share B1, which frees {{fact:freed_balls}}.

![Proposed pin map](build/route_pinmap.png)

**Flexible placement (proposal; you decide placement).** You allowed moving nearby passives, top or bottom, for the A2 routes. Parts moved in the flexible runs, from the board or from the placement as is to the proposal:

{{table:flex_moves.csv}}

The first two iterations (kept below) moved only the DRVDD decoupling capacitors and, in iteration 1, the series arrays; no nearby existing passive was moved, although the nets they left open were analog and bus lines, not capacitor nets. That was a gap. The study's classification of the iteration-1/2 open nets (`/ADC1-`, `/ADC2+`) was "proposed placement", so iteration 3 moved the four existing 49.9 ohm input resistors (R97 to R100) from U8's east face to x 163.8, next to the U45 jumper pads: it shortens the 13 mm run of `/ADC1-` down the crowded east strip. On the cleaned boards (first sample) the open nets besides the supply links are {{fact:r_a2f_open_other}} for A2 flexible and {{fact:r_a2mf_open_other}} for A2m flexible; `/ADC1-` and `/ADC2+` are not among them in either run. The 100 pF input capacitors stay at the pins. Existing parts not moved: the U30 decoupling and every IC (fixed by the rule), the RF chain, and the flash and SPI parts south of U8 (U40, R118, C252, the SPI test pads), which the classification does not name as blockers of any open net. These are my reading of the router's blocker counts, not a proof that moving them would not help. Iterations 4 to 6 (bottom-side port A arrays; two other positions of R97/R99) were worse. The iteration records:

{{table:flex_iterations.csv}}

**Run-to-run spread.** Every run was routed twice on the identical cleaned input (the first sample is `sim/route.json` and the figures; the second is in `sim/route_iterations.json`, `repeat_cleaned`):

{{table:route_repeat.csv}}

Completion differs by up to {{fact:rep_max_diff}} nets between the two samples of a run (A2 as is: {{fact:rep_a2}}), which is as large as the differences between the as-is and flexible runs (first sample: A2 {{fact:r_a2_routed}}/{{fact:r_a2_wanted}} against {{fact:r_a2f_routed}}/{{fact:r_a2f_wanted}}, A2m {{fact:r_a2m_routed}}/{{fact:r_a2m_wanted}} against {{fact:r_a2mf_routed}}/{{fact:r_a2mf_wanted}}). So the completions are within run-to-run noise, and which nets stay open changes from sample to sample; completion alone does not show an advantage of the flexible placement. The two flexible runs before the cleanup are kept in `route_iterations.json` (`repeat_of_iteration_3_before_cleanup`).

**Result per run.** Completion is read from `kicad-cli pcb drc` on the scratch board (the router's own unrouted count includes ignored supply nets).

{{table:route_runs.csv}}

![A1 layers](build/route_a1_layers.png)

![A2 layers, as is](build/route_a2_layers.png)

![A2m layers, flexible placement](build/route_a2mf_layers.png)

Open nets and why:

{{table:route_open.csv}}

- **A1** needs no layout change: all 12 data lines, OTR_A, OTR_B, OEB/PDWN, the clocks and MUX_SELECT routed (first sample); longest {{fact:r_a1_longest}} mm ({{fact:r_a1_longest_net}}), {{fact:r_a1_vias}} signal vias, {{fact:r_a1_nogndvia}} of them without a GND via within 1 mm (every run: {{fact:nogndvia_all}}; the new signal vias without a GND via within 1 mm, per run, are also in the run table). Open besides the GND artifact: {{fact:r_a1_open}}, a supply link. The clock skew is {{fact:r_a1_skew}} ps, which {{fact:a1_skew_verdict}}; over the two samples it was {{fact:rep_a1_skew}} ps (limit "< 100 ps", p.19, strict, so 100.0 ps is not met; samples: {{fact:rep_a1_skew_meets}}). The three clock branches (CLK_A, CLK_B, MUX_SELECT through R21) differ in length, so the limit is met or missed by chance; matching them is a layout job.
- **A2** as is (first sample) leaves {{fact:r_a2_open}} open: {{fact:r_a2_open_other}} besides the supply link. A2m as is leaves {{fact:r_a2m_open}}; A2 flexible {{fact:r_a2f_open}}; A2m flexible {{fact:r_a2mf_open}}. Every run leaves at least one supply link (/3V3D or /fpga/adc/3V0) open (the AVDD pins have no L3 pour under the body). Runs that routed every data net: {{fact:runs_all_data}}. The second sample of A2 as is completed far more nets ({{fact:rep_a2}}), so the open data and control nets of the first sample are partly router limits and not only blocks of the placement; the "why" column says which. The open analog and reference lines (REFHB, REFLB, /ADC2-) and the supply links are jobs for the user's layout.
- **New DRC** (table; new = not in the 2-RX baseline): {{fact:drc_err_min}} to {{fact:drc_err_max}} new errors per run and {{fact:shorts_total}} shorts in the five runs. By run: A1 {{fact:r_a1_drc_types}}; A2 {{fact:r_a2_drc_types}}; A2m {{fact:r_a2m_drc_types}}; A2 flexible {{fact:r_a2f_drc_types}}; A2m flexible {{fact:r_a2mf_drc_types}}. The clearance error is the same item in every run (a fan-out GND via against pad 2 of C220 on L6; `fanout()` approximates pads by capsules); the track_dangling errors are stubs of supply links the router left unfinished (items in the table). **Solder-mask bridges** are reported as totals, not as "new" items: a match of new against baseline items by their description is unreliable for them (DRC words the same RF-chain bridge differently from run to run, so that count differed by up to about 20 between DRC runs of one board). Totals on the routed boards against the baseline: A1 {{fact:r_a1_mask}}; A2 {{fact:r_a2_mask}}; A2m {{fact:r_a2m_mask}}; A2 flexible {{fact:r_a2f_mask}}; A2m flexible {{fact:r_a2mf_mask}}: the routing adds no net bridges ({{fact:mask_min}} to {{fact:mask_max}} against {{fact:mask_base}}, the total itself moves by one or two between DRC runs). Classified by item, {{fact:mask_study_total}} bridges over the five runs touch a study signal net or a study or moved part (the table column). The library-footprint warnings are "library not in the configuration" on existing parts, compared as totals ({{fact:lib_total}} in the baseline); the scratch project was given the board's own `fp-lib-table` so the project library resolves.

{{table:route_drc.csv}}
- **Keep-outs.** The rule is a study criterion, not a datasheet number: the datasheet (`adi-ad9238-datasheet` p.17) says only to keep digital noise off the clock and gives no spacing, so a data net must keep at least {{fact:keep_mm}} mm (2 x the 0.127 mm trace width, the 3W pitch rule of thumb) edge to edge, same layer, from /ADC_CLK and from the analog input nets; the board's own DRC minimum clearance is {{fact:drc_clearance}} mm and is what the runs must meet as a hard rule. Result per run:

{{table:keepout.csv}}

  Runs that meet the criterion on both counts: {{fact:keep_meets}}. Runs that fail it: {{fact:keep_fails}}; all are above the DRC minimum (the closest is {{fact:keep_min_mm}} mm against {{fact:drc_clearance}} mm), so the failures are layout-quality items for you (spacing the data lines from the clock), not rule violations. The second samples' gaps are in the run-to-run table above.

![Length per output](build/route_lengths.png)

**Rules and checks:**

{{table:rules.csv}}

Series termination: the AD9238 has no output resistor, and its evaluation boards use 22 ohm (`adi-ad9238-datasheet` p.23, p.34). Every output has one, but in A2 the ADC-to-resistor stub reaches {{fact:a2_maxadc_min}} to {{fact:a2_maxadc_max}} mm (longest per run), not "at the ADC". Impedance: IPC-2141 estimate from the board stackup, 0.127 mm traces, {{fact:z0_l1}} ohm on L1 and L6 and {{fact:z0_l4}} ohm on L4. At an assumed 1 ns edge (no IBIS model on file: `adi-ad9238-ibis` is a user-fetch row) the critical length is {{fact:crit_l1}} mm on L1/L6 and {{fact:crit_l4}} mm on L4, so the longest net of a run (A1 {{fact:r_a1_longest}} mm, A2 {{fact:r_a2_longest}}, A2m {{fact:r_a2m_longest}}, A2 flexible {{fact:r_a2f_longest}}, A2m flexible {{fact:r_a2mf_longest}} mm) is over the L4 length in: {{fact:crit_over_l4}}; over the L1/L6 length in: {{fact:crit_over_l1}}. This compares the whole length of the longest net with the length of one layer's limit, so it is a flag for lines to look at, not a verdict. The 22 ohm arrays and the L1 routing are the answer; the user decides whether to route the longest lines on L1. Timing: tPD 2.0 to 6.0 ns (p.6); A1 has a valid window of {{fact:r_a1_valid}} ns per half period, A2 {{fact:r_a2_valid}} ns per edge. The A1 clock skew ({{fact:r_a1_skew}} ps against 100 ps, so it {{fact:a1_skew_verdict}}; {{fact:rep_a1_skew}} ps over the two samples) is not controlled by the layout: the three nets are unequal in length, so A1 needs them matched. The A2 runs' skew ({{fact:a2_skew_min}} to {{fact:a2_skew_max}} ps) {{fact:a2_skew_verdict}} (p.17).

# 4. Input

Method: `adc_input.py`, the analysis 11 method on both 2-RX channels in one LTspice netlist, with the AD9238 input (5 pF switched-capacitor sample load, 7 pF per pin, p.4 and p.16 Fig. 32); {{fact:n_runs_ltspice}} runs; one channel reproduces analysis 11 to 0.001 LSB. The AD9238 has no VCM output, so U45 needs a bias: **proposal**: one 1 k / 1 k divider from 3V0 per channel on /ADC_VCMA and /ADC_VCMB, each keeping today's 2.2 uF and two 100 nF caps ({{fact:vcm_ma}} mA total; one shared divider gives 1.5 mA and the same settling and noise). Bias node {{fact:in_vcm}} V, inside VREF/2 to (AVDD + VREF)/2 (p.16).

![Settling and noise](build/adc_input_settling_noise.png)

{{table:input.csv}}

- **Settling** in 12.5 ns at 1 MHz and -1 dBFS: {{fact:in_keep_ad}} LSB total with the sample capacitor holding its charge, {{fact:in_reset_ad}} LSB total with it discharged (the worst case; today {{fact:in_reset_today}}). On the non-linear part, against the 0.5 LSB mark of analysis 11, {{fact:in_nonlin_ad}} LSB (keep) and {{fact:in_reset_nonlin_ad}} LSB (reset). A gain and delay term remains, as today.
- **Clipping** at 3x overdrive: pins {{fact:in_pin_min}} to {{fact:in_pin_max}} V, {{fact:in_clip_margin}} V inside AVDD + 0.3 V ({{fact:in_clip_margin_min}} V at AVDD -2 %; with AVDD 3.3 V {{fact:in_clip_margin_33}} V).
- **Dynamic range:** {{fact:dr_ad_nyq}} dB to 20 MHz and {{fact:dr_ad_band}} dB after decimation by 20, against the LTC2292's {{fact:dr_lt_nyq}} and {{fact:dr_lt_band}} dB: loss {{fact:dr_loss_nyq}} and {{fact:dr_loss_band}} dB. Both sheets define SNR relative to the signal (AD9238 p.15, LTC2292 p.15), so 70.3 dBc at -0.5 dBFS is {{fact:snr_ad}} dBFS and 71.4 dB at -1 dBFS is {{fact:snr_lt}} dBFS. Analysis 11 and the temporary deck took 71.4 as dBFS; on that reading the loss is {{fact:dr_loss_band_a11}} dB, and the deck's +0.18 dB reproduces ({{fact:deck_repro_band}} dB) from its own inputs.
- **SFDR** {{fact:sfdr_ad}} dBFS (p.5, 2.4 MHz) against {{fact:sfdr_lt}} dBFS (LTC2292 p.3): harmonic ghosts 3.5 dB higher. With the assumed 1 ms chirp at 2 MSPS the per-bin floor is {{fact:floor_bin}} dBFS, so a near-full-scale target's 2nd or 3rd harmonic sits {{fact:ghost_above_ad}} dB above it (LTC2292 {{fact:ghost_above_lt}} dB), at 2x or 3x its range, only for targets under {{fact:h2_range}} m (2nd) and {{fact:h3_range}} m (3rd).
- **Crosstalk** {{fact:xt_ad}} dB (p.5) against {{fact:xt_lt}} dB: both channels see the same scene, so it is a phase error, {{fact:phase_err_ad}} degrees, {{fact:angle_err_ad0}} degrees of angle at broadside ({{fact:angle_err_ad60}} at 60 degrees, lambda/2 spacing assumed; LTC2292 {{fact:angle_err_lt0}}). Negligible either way. SHARED_REF low keeps the references independent (better isolation, p.19).

Not modelled: RF-chain noise at the pins (rf-01), charge injection, U45 die and package coupling.

# 5. Decisions left to you

{{table:decisions.csv}}

Notes on the recommendations:

- A1 is the smaller change: today's balls, today's bus, and the board routes it as is apart from {{fact:r_a1_open}} (a supply link). The bus runs at twice the sample rate (half-period valid window {{fact:r_a1_valid}} ns), and its clock skew is not controlled: {{fact:rep_a1_skew}} ps in two samples against the 100 ps limit, so the three clock branches need length matching.
- A2 gives each channel its own bus and a 25 ns capture window, and fits the AD9238's separate-reference isolation, but no run completes every net; {{fact:runs_all_data}} route every data net in the first sample, and every run leaves a supply link open, with analog or reference lines in some (REFHB, REFLB, /ADC2-). A2 as is routed {{fact:rep_a2}} nets in its two samples, so A2's completion is noisy under this router and depends on the placement freedom you allow.
- The U39 recommendation is the part in section 2; both choices are independent of A1 or A2.

# 6. Firmware impact (read only)

From the firmware survey in `docs/directives/fnd-01.md` (the firmware repo `davidmhunt/fmcw3-ckflight-fw` is not changed): today adc.vhd captures channel 1 on the rising edge and channel 2 on the falling edge of the 40 MHz clock from one 12-bit two's-complement bus (L2 ... E2), with the pins in `pinout.xdc` and OTR on C2 and M1, OEB on B2 and P1, shutdown on B1 and N2. The ADC clock is not an FPGA port.

- **A1:** keep the single bus and the two-edge capture. After a MUX_SELECT rising edge each port carries its channel; after the falling edge the other (p.19). MUX_SELECT is tied to the clock net, so the edge-to-channel assignment must be checked against which AD9238 channel carries which receiver (a capture check in bring-up). DFS tied to AVDD gives two's complement (p.19), so the sign handling stays. No new pin constraints.
- **A2:** both ports, MUX_SELECT high. adc.vhd takes two buses captured on the same (rising) edge; twelve new ports with constraints on {{fact:port_a_balls}} (LVCMOS33 in bank 35). The 40 MHz capture clock phase against the longer routes should be checked; the valid window is about {{fact:r_a2_valid}} ns per edge. A2m shares OEB and PDWN on B2 and B1, so the constraints for P1 and N2 go away and one OEB and one PDWN signal control both channels (power-down of one channel alone is lost).

# 7. What par-16 will change

{{table:changes.csv}}

Placement and routing of the real board stay yours. `docs/board-changes.md` has a `proposed` row for U8 with this analysis as evidence.

# 8. Sources

`adi-ad9238-datasheet` (Rev. D, p.4, p.5, p.6, p.7, p.13, p.15, p.16, p.17, p.18, p.19, p.23, p.34), `adi-ltc2293-2292-2291-datasheet` (p.2, p.3, p.15), `ti-lp5907-datasheet` (p.4 rating and Tj limit, p.5 theta-JA, noise, PSRR, current limit), `ti-tlv755p-datasheet` (p.3 pinout, p.4 rating, p.5 theta-JA, p.6 dropout, PSRR, noise), `richtek-rt9013-datasheet` (p.2 pinout, p.3 ratings, theta-JA, noise, p.4 PSRR, p.7 PSRR graph), `ti-lmr51420-datasheet` (p.7 efficiency graphs), `st-ld39200-datasheet` (p.1), `tdk-mpz2012s101a-datasheet` (p.1), `coilank-aps1040m330a-datasheet` (p.6), `amd-ds181-artix7-datasheet` (p.3), the scripts `power.py`, `route.py`, `adc_input.py` and their json in `sim/`. Graph readings are named where they appear. Router: Freerouting v2.5.0 (GPLv3), pinned in `software/manifest.yaml`.
