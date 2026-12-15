# Engineering Analysis Suite (`analysis/`)

Canonical 2-RX engineering analyses (`PLAN.md` Pillar 3). Each semantic domain stands alone,
evaluates the live `kicad/` netlist via `analysis/_shared/netlist.py`, reads shared specs from
`spec/`, publishes cross-domain quantities to `analysis/_shared/handover/<domain>.yaml`, and renders
exclusively through `tools/cardkit/` (`cards.yaml`).

## Domains

- `power/` — 12 V input, bucks, LDOs, rails, loads, passives (prototype slice in Step 2; full breadth in `brd-01`)
- `thermal/` — Board heat, junction temps, BOM rated-temp audit (`brd-02`)
- `sequencing/` — Power-up, power-down, 12 V removal, supervisors, cross-rail pins (`brd-03`)
- `rf_chain/` — VCO → PA → TX, LO → mixer, RX1/RX2 LNA/balun/mixer & bias (`brd-04`)
- `if_adc/` — Mixer → IF amp → LTC2292 ADC → decimator (`brd-05`)
- `supply_noise/` — Buck & PA-keying ripple/noise at sensitive supply pins (`brd-06`)
- `layout/` — 2-RX RF trace impedance, ERC/DRC triage, datasheet layout screen (`brd-07`)
- `clocks/` — 40 MHz TCXO, U6 buffer, ADF4158 PLL loop, phase noise, chirp (`brd-08`)
- `digital_io/` — FPGA banks/VCCO, config/JTAG, USB FT2232H, SD, SPI/enables (`brd-09`)
- `spurs/` — Clocks/bucks/USB/PFD harmonics vs IF & RF bands, TX 2nd harmonic (`brd-10`)
- `system/` — REQ-01..11 compliance, board parameters, ranked depth backlog (`brd-11`)

Shared code, PDF-verified part constants (`_shared/parts/`), simulator-agnostic caching and
regime-specific simulation building blocks (`_shared/sim/{cache.py,spice/,rf/}`), and published
hand-overs (`_shared/handover/`) live in `analysis/_shared/`. Each domain owns its own focused
block testbenches (`sim/`, `deep/<topic>/`) and lists only the exact shared libraries it consumes
in `freshness.yaml` to avoid cross-domain staleness cascades. Pre-reset analyses (`00_baseline`
through `35_supply_noise`) are temporarily archived in `archive/analysis/` for porting reference
and deleted at the close of Step 4 (`brd-11`).
