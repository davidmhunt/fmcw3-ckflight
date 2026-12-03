# 17_rf_chain: runbook

The RF level plan of the radar: the chain from the VCO to the ADC traced from the netlist, per-stage
gain, noise figure and limits, the running power at every node and the margins (rf-01). This runbook
is complete for steps 1 and 2 (the chain files and the stage table); later steps of rf-01 extend it.

## Rebuild everything

```
./run tools/build_report.py analysis/17_rf_chain
```

Reads `chain.yaml`, `chain_1rx.yaml` and `stages.csv` (later steps add the level model). Rewrite the stage
table with `./run uv run python analysis/17_rf_chain/build_stages.py` (needs the par-02 vendor files, see
below). Writes the
report and deck to `reports/17_rf_chain.*`. It needs no simulator. The report sources `writeup.md` and
`deck.yaml` do not exist yet (step 5 of rf-01), so this command does not build today.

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

## Known gaps

- The writeup, deck, level model and passive checks are later steps of rf-01.
- Assumed, not published: DC-block loss 0.1 dB each, U14-to-SMA loss 0.5 dB and the 15 dB coupling of the
  printed coupler Z1, connector and via loss. Read from graphs (+-0.2 to 0.5 dB): TRF37A73 NF 5.7 dB and
  OP1dB 9.3 dBm at 5.8 GHz, PAT1220 6 dB attenuation. The ADL5802 figures are at 5.5 GHz, VSET 4.8 V (the
  board's VSET bias is R49 2 k, R50 DNP, not evaluated), and their gain includes the balun and a transformer
  the board does not have. The 1-RX baluns carry the TDK maximum loss, no typical.
- analysis/02_pa says the PAT1220 is rated DC-3 GHz only; the Susumu sheet (p1) gives DC-10 GHz for the
  PAT1220 (the DC-3 GHz column is the PAT1632).
- U14's Value field still reads TQP5525 (MPN QPA9501TR13): the chain follows the MPN.
