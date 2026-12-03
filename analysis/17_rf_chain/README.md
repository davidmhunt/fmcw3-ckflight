# 17_rf_chain: runbook

The RF level plan of the radar: the chain from the VCO to the ADC traced from the netlist, per-stage
gain, noise figure and limits, the running power at every node and the margins (rf-01). This runbook
is complete for steps 1 to 3 (the chain files, the stage table, the level model); later steps of rf-01 extend it.

## Rebuild everything

```
./run tools/build_report.py analysis/17_rf_chain
```

Reads `chain.yaml`, `chain_1rx.yaml`, `stages.csv` and the level model outputs. Rewrite the stage table
with `./run uv run python analysis/17_rf_chain/build_stages.py` (needs the par-02 vendor files, see below),
then the level plan with `./run uv run python analysis/17_rf_chain/level_plan.py [--targets NAME]` (any set in
`analysis/targets/`; the default set writes `levels.csv` and `level_plan.json` here, another set writes to
`build/NAME/`, git-ignored). Writes the report and deck to `reports/17_rf_chain.*`. It needs no simulator.
The report sources `writeup.md` and `deck.yaml` do not exist yet (step 5 of rf-01), so this command does not
build today.

## Simulations and models

No simulation yet. Step 1 is a netlist trace, checked by a test:

- Trace: `kicad-cli sch export netlist --format kicadsexpr kicad/fmcw3.kicad_sch` (and
  `kicad-1rx/fmcw3_1rx.kicad_sch` for the 1-RX board) on the goal branch; the chain files record each
  stage's refdes, value, MPN, sheet and the net on each pin. Reproduce the check with
  `./run uv run pytest tests/test_level_plan.py -q`.
- Stage table (step 2): `build_stages.py` holds every number with its source and writes `stages.csv`.
  Vendor S-parameters are read at 5.8 GHz from `datasheets/files/` (TRF37A73 `.s2p` in the SLAM237 zip,
  QPA9501 `.s2p`, Johanson 5400BL15B050 `.s3p`; fetch them with `./run tools/fetch_sources.py`). Hand
  calculations in the script: the 3 x 16.9 ohm splitter star (-6.05 dB), balun loss as the power sum of S21
  and S31. Nothing to open in a GUI: it is a table.
- Level model (step 3): `level_plan.py` is a Python model, no simulator, nothing to open in a GUI (read
  `levels.csv` in a spreadsheet). Per board it runs the TX path (VCO to SMA) and the LO path (PA output
  through the coupler Z1, pad U3, balun U26 to the ADL5802 LO pins) at three corners (typ; low: VCO -1 dBm, PA
  gain and P1dB 29.5; high: PA gain 36 dB), the PA-off bound on the LO, the ADF4158 RFIN, the receive path from
  the antenna to the mixer (Friis NF, margin to each stage's 1 dB point and maximum input) for TX leakage at the
  target-set isolation and for a strong target, the radar equation for sensitivity and range, and the IF chain
  (half-circuit transfer of L12/L13, C13, C9/C16, R26 and the LT6232 feedback network; the 121-tap firmware FIR
  from `data/fir_hpf_400khz_gain16.coe`, a copy of the upstream firmware file). Probe: the margin columns of
  `levels.csv` (negative = past the point), `level_plan.json` for the statuses. Rules: margin = input 1 dB point
  minus input level; fail below 0 dB, marginal below 3 dB. The assumptions the target set does not hold (RCS 1 m2
  and 100 m2 at 20 m, 13 dB detection SNR, 1 ns leakage delay, 700 kHz reference beat) are in `ASSUMED` in the
  script and in the JSON.
- ADF4158 phase detector: the datasheet limit is 32 MHz (adi-adf4158-datasheet p4 Table 1; p25 says the PFD
  cannot run above 32 MHz because of the speed of the sigma-delta circuit). The firmware runs 40 MHz / R = 1 =
  40 MHz (`FMCW3_App/src/helloworld.c`: `FREQ_REF` 40000000, `FREQ_PFD FREQ_REF / 1`, comment "max pfd is
  32mhz" on the R2 write). Over the limit by 8 MHz: an open decision for the user (see `level_plan.json`
  `pll_pfd`): R counter 2 (or RDIV2) gives 20 MHz, N 145 -> 290, in-band phase noise +3.0 dB, loop gain halved
  at the same charge pump current (4.69 mA now, 5 mA maximum, so the 9.4 mA needed is out of reach: the loop
  filter changes, for sim-03); firmware must change `FREQ_PFD` and the R field of R2 together.

## Inputs and sources

- `kicad/fmcw3.kicad_sch` and its sheets (2-RX board, with par-16's AD9238 applied).
- `kicad-1rx/fmcw3_1rx.kicad_sch` and its sheets (1-RX board), `parts/rx1_changes.csv` (which parts differ).
- `parts/final_parts.csv` for the part choices (QPA9501TR13 for U14 per par-07, ADL5802 for U29).
- Datasheets and vendor files by par-02 manifest id (`datasheets/manifest.yaml`); each stage row cites the id,
  the PDF page and the test condition. Not on file (user-fetch, `docs/user-fetch.md`): the SKY65404, ADL5802
  and PAT1220 S-parameter files and the TDK HHM1907B1 S-parameters; those stages use datasheet numbers.
- `analysis/02_pa/candidates.yaml` (par-07) for the assumed 0.1 dB DC-block loss and the 0.5 dB U14-to-SMA loss.

## Outputs

- `chain.yaml`: 2-RX chain (TX, LO, PLL feed, receive paths P1 to ADC A and P2 to ADC B).
- `chain_1rx.yaml`: 1-RX chain (one receive path; TDK HHM1907B1 baluns U26 and U27, labelled datasheet-only).
- `levels.csv`, `level_plan.json` (step 3, default target set): the node tables of every scenario and the
  checks, each with an explicit pass, marginal or fail; `data/fir_hpf_400khz_gain16.coe` is the firmware's
  decimation filter (input to the IF model).
- `stages.csv`: one row per stage (51 rows): gain or loss, NF, output P1dB, maximum input (and minimum input
  for the mixer LO and PLL RFIN), VCO output level, ADC full scale and SNR, each with a source cell;
  `data_basis` says datasheet, datasheet+s2p, datasheet-only, computed, assumed or unpublished.

## Tests

- Every refdes, value, MPN, sheet, pin and net of both chain files against the netlist, and each path
  connected stage to stage: `./run uv run pytest tests/test_level_plan.py -q`.
- `stages.csv`: it is what `build_stages.py` writes; every stage of both chain files has a row; every number
  has a source naming a manifest id and page (or `computed:`, `assumed:`, `derived:`); cited ids exist in the
  manifest; S-parameter values against the vendor files; the splitter star, YAT-3A+, PAT1220, QPA9501,
  SKY65404, ADL5802 LO range, ADF4158 RFIN, ADC and IF gain values against hand-worked or datasheet numbers
  (same command).
- Level model (same command): hand-worked Friis cascade, TX levels (24.43 dBm at the SMA, 0.57 dB under 25),
  LO drive (3.10 dBm typ, 7.10 dBm at the high corner, -28.9 dBm bound with the PA off), ADF4158 RFIN, PFD
  against 32 MHz and the R counter option, radar equation, kT B F, beat frequency, the mixer balun add-back,
  the leakage compression margin (2.17 dB at U9/U13), IF noise and response, the FIR response, the status of
  each check, a changed target set, and that `levels.csv` and `level_plan.json` are current.

## Known gaps

- The writeup, deck and passive checks are later steps of rf-01.
- Level model assumptions: PA, VCO and coupler corners are the datasheet spread (VCO maximum power is not
  published, so the high corner keeps the typical VCO); the 15 dB coupling and the 0.5 dB output loss are
  assumed (stages.csv); the QPA9501 off-state isolation is not in the datasheet, so the PA-off LO is a bound.
  The IF stage is derived, not measured: the ADL5802 IF output is open collector and the datasheet figures are
  into 200 ohm differential, the board has 49.9 ohm pull-ups, so the IF voltage is scaled by 99.8/200 and the
  IF amplifier noise (1.1 nV/rtHz, 1 pA/rtHz at 10 kHz, p3) and ADC noise (SNR spec over the Nyquist band) are
  referred to the mixer input; mixer output impedance and the 1/f noise of the op amp are not modelled. The
  as-built sensitivity assumes the only decimation filter is the survey's FIR (a high-pass with 16x gain from 1 to
  20 MHz, so no anti-alias filtering and the ADC noise folds about 24x into the 1 MHz output band); a second
  filter elsewhere in the FPGA (not in the survey) would remove that, and the "ideal filter" numbers apply.
  RCS, detection SNR, the strong target and the leakage delay are not in the target set (assumed, in the JSON).
- Assumed, not published: DC-block loss 0.1 dB each, U14-to-SMA loss 0.5 dB and the 15 dB coupling of the
  printed coupler Z1, connector and via loss. Read from graphs (+-0.2 to 0.5 dB): TRF37A73 NF 5.7 dB and
  OP1dB 9.3 dBm at 5.8 GHz, PAT1220 6 dB attenuation. The ADL5802 figures are at 5.5 GHz, VSET 4.8 V (the
  board's VSET bias is R49 2 k, R50 DNP, not evaluated), and their gain includes the balun and a transformer
  the board does not have. The 1-RX baluns carry the TDK maximum loss, no typical.
- analysis/02_pa says the PAT1220 is rated DC-3 GHz only; the Susumu sheet (p1) gives DC-10 GHz for the
  PAT1220 (the DC-3 GHz column is the PAT1632).
- U14's Value field still reads TQP5525 (MPN QPA9501TR13): the chain follows the MPN.
