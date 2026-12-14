# Index of the analyses

Generated from [`index.yaml`](index.yaml) by `tools/analysis_index.py`; edit that file, never this one. `tests/test_analysis_index.py` fails when a folder is missing from the file or this page is out of date.

Status: **current** (read and rebuilt), **superseded by NN** (kept because later analyses still read it), **reference** (an early record, archived), **fallback** (a record of a design that is not the board).
Built reports are gitignored; rebuild one with `./run tools/build_report.py analysis/NN_name`.

## Reading order of the current analyses

1. [`30_requirements`](30_requirements/README.md): Requirements, limits and findings register
2. [`31_power`](31_power/README.md): Power tree
3. [`32_sequencing`](32_sequencing/README.md): Power sequencing
4. [`33_rf_chain`](33_rf_chain/README.md): RF chain
5. [`34_if_adc`](34_if_adc/README.md): IF chain and ADC
6. [`35_supply_noise`](35_supply_noise/README.md): Supply noise

## Every folder

| Folder | Title | Status | Directive | Question | Report |
|---|---|---|---|---|---|
| [`00_baseline`](00_baseline/README.md) | Inherited board baseline | reference | fnd-04 | How many ERC and DRC items does the inherited board carry, and which goal handles each? | `reports/archive/00_baseline.pdf`, `reports/archive/00_baseline_ppt.pdf` |
| [`01_parts`](01_parts/README.md) | First parts report | reference | par-03 | Does every BOM line have an orderable part; JLC, consign or hand-solder; what does it cost? | `reports/archive/01_parts.pdf`, `reports/archive/01_parts_ppt.pdf` |
| [`02_pa`](02_pa/README.md) | PA replacement for the discontinued TQP5525 | reference | par-07 | Which replacement for U14 meets the board's requirements, and what would each cost the board? | `reports/archive/02_pa.pdf`, `reports/archive/02_pa_ppt.pdf` |
| [`03_sourcing`](03_sourcing/README.md) | Sourcing of the lines JLC could not assemble | reference | par-09 | How does each line JLC could not assemble get onto the board, JLC first, and at what cost? | `reports/archive/03_sourcing.pdf`, `reports/archive/03_sourcing_ppt.pdf` |
| [`11_board_1rx`](11_board_1rx/README.md) | 1-RX board | superseded by 34 | rx1-02 | What turns the 2-RX board into the 1-RX board, and can it stream samples to the PC? (1-RX is shelved; 32 still reads its adc_input.json and route_space.csv) | `reports/archive/11_board_1rx.pdf`, `reports/archive/11_board_1rx_ppt.pdf` |
| [`12_rail_loads`](12_rail_loads/README.md) | Rail loads and buck inductors | superseded by 31 | par-11 | Does the buck inductor hold the real rail currents of 1V0, 3V8 and 5V6? (fallback record; 32 still reads its currents.json) | `reports/archive/12_rail_loads.pdf`, `reports/archive/12_rail_loads_ppt.pdf` |
| [`13_parts_final`](13_parts_final/README.md) | Parts decisions record | current | par-13 | What was decided for every part on both boards, with options, sourcing and follow-ups? | `reports/13_parts_final.pdf`, `reports/13_parts_final_ppt.pdf` |
| [`14_parts_availability`](14_parts_availability/README.md) | Parts availability | current | par-21 | Is every fitted part in stock for the board quantity, by route, and what is the purchase list? | `reports/14_parts_availability.pdf`, `reports/14_parts_availability_ppt.pdf` |
| [`15_rx1_powerup`](15_rx1_powerup/README.md) | 1-RX power-up | superseded by 32 | rx1-05 | On the 1-RX board, do the ADC pins stay inside their clamp limits through power-up, and does the FPGA come up in order? (fallback record) | `reports/archive/15_rx1_powerup.pdf`, `reports/archive/15_rx1_powerup_ppt.pdf` |
| [`16_adc_2rx`](16_adc_2rx/README.md) | AD9238 as the 2-RX ADC | superseded by 34 | par-15 | Can U8 become the JLC-stocked AD9238 (power, routing, input drive)? (34 replaces its IF and ADC input models, 31 its power model; 34 still reads its adc_input.json) | `reports/16_adc_2rx.pdf`, `reports/16_adc_2rx_ppt.pdf` |
| [`17_rf_chain`](17_rf_chain/README.md) | Leftover of the move to 33_rf_chain | superseded by 33 | ana-03 | None. Untracked leftover holding only build/ and __pycache__/; delete it (directive ana-11). | none |
| [`18_impedance`](18_impedance/README.md) | RF trace impedance | current | rf-02 | What impedance do the RF segments have from the board geometry and the JLC stackups, and which stackup and widths? | `reports/18_impedance.pdf`, `reports/18_impedance_ppt.pdf` |
| [`19_schematic_changes`](19_schematic_changes/README.md) | Schematic change record | current | par-17 | Which schematic changes are applied to which board, on whose decision, and what is the Update PCB list? | `reports/19_schematic_changes.pdf`, `reports/19_schematic_changes_ppt.pdf` |
| [`20_adc_2rx_apply`](20_adc_2rx_apply/README.md) | AD9238 applied to the 2-RX (fallback) | fallback | par-20 | Thermal, supply rejection and power-up of the AD9238 and RT9013 at commit f9f6565, not the board as designed (power-up superseded by 32; 35 imports its psrr.py) | `reports/archive/20_adc_2rx_apply.pdf`, `reports/archive/20_adc_2rx_apply_ppt.pdf` |
| [`22_runbooks`](22_runbooks/README.md) | Runbook index and run results | superseded by INDEX.md | par-19 | Which analyses have a runbook and do its commands run? (lists only analyses up to 31; this index replaces the list) | `reports/22_runbooks.pdf`, `reports/22_runbooks_ppt.pdf` |
| [`30_requirements`](30_requirements/README.md) | Requirements, limits and findings register | current | spec-01 | What must the 2-RX board do, which limits do the analyses judge against, and what does the board give the link budget? | `reports/30_requirements.pdf`, `reports/30_requirements_ppt.pdf` |
| [`31_power`](31_power/README.md) | Power tree | current | ana-01 | Do the rails, bucks, regulators, thermal model and 12 V input hold at worst case? | `reports/31_power.pdf`, `reports/31_power_ppt.pdf` |
| [`32_sequencing`](32_sequencing/README.md) | Power sequencing | current | ana-02 | How do the rails come up and go down, and are the ADC pins and the FPGA order within limits? | `reports/32_sequencing.pdf`, `reports/32_sequencing_ppt.pdf` |
| [`33_rf_chain`](33_rf_chain/README.md) | RF chain | current | ana-03 | What are the TX power, LO drive, receive gain, noise figure and overload margins from the VCO to the mixer output? | `reports/33_rf_chain.pdf`, `reports/33_rf_chain_ppt.pdf` |
| [`34_if_adc`](34_if_adc/README.md) | IF chain and ADC | current | ana-04 | What do the IF response, noise, range, aliasing and headroom give from the mixer output to the decimated samples? | `reports/34_if_adc.pdf`, `reports/34_if_adc_ppt.pdf` |
| [`35_supply_noise`](35_supply_noise/README.md) | Supply noise | current | ana-05 | What supply ripple and noise reach the VCO, ADC, mixer, IF amplifier and clock, and what does it cost in dBFS and at the antenna port? | `reports/35_supply_noise.pdf`, `reports/35_supply_noise_ppt.pdf` |
