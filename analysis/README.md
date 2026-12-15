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
- `bringup/` — Test-point coverage, rail isolation options, staged first-power-up procedure generating `docs/bringup-procedure.md` (`brd-12`; publishes no hand-over)
- `system/` — REQ-01..11 compliance, board parameters, cross-domain audit, ranked depth backlog (`brd-11`; publishes no hand-over)

## Rules & Shared Infrastructure

- **Strict domain-level DAG (Rule 5 Option A):** `power/` evaluates divider/passive TCR over `ambient` (`0–70 °C`) and fixed `rated_bound` (`0–155 °C`) without consuming `thermal.yaml`, publishing `power.yaml` non-placeholder in one pass; `thermal/` (`brd-02`) consumes `power.dissipation` and asserts FPGA `Tj <= 100 °C` and BOM temperature ratings.
- **Shared code & data (`analysis/_shared/`):** Live KiCad netlist loader + SPICE-vs-KiCad topology/MPN verifier (`netlist.py`), PCB part geometry (`board.py`), PDF-verified part constants (`_shared/parts/`, curve-aware table-text checked via `analysis_kit.Constants.verify_pdf_tables`), simulator-agnostic caching and regime-specific SPICE/RF helpers (`_shared/sim/{cache.py,spice/,rf/}` with `uic` rejection and mode-separated DC/ripple settling proofs), shared corners (`corners.yaml`), and published hand-overs (`_shared/handover/<owner>.yaml` for all 10 publishing physics domains).
- **Commands:** Run `./run uv run python tools/analyze.py <domain>` to build, `--stale` for staleness, or `--check --strict-numbers [--breadth-only] [--no-placeholders] <domain>` to verify cleanly without mutating tracked files. See [`docs/analysis-rubric.md`](../docs/analysis-rubric.md) for the mandatory per-directive two-part `verifier` audit protocol.
- **Planned evaluations (`spec/evaluations.yaml`):** each `coverage.yaml` row names the evaluations it answers (`answers: [PWR-01]`; a weaker method than planned needs `method_changes: {PWR-07: "why"}`). `tools/evaluations.py --check <domain>` (also run by `analyze.py --check`) fails while a planned evaluation of the domain has no answering row; `--write` regenerates the tables in `docs/directives/` and the status page [`docs/evaluations.md`](../docs/evaluations.md). The independent audit is recorded per evaluation in `<domain>/audit.yaml` (`tools/evaluations.py --audits`).
- **Stand alone (Rule 7):** a new analysis may be informed by earlier work but never reads, imports, cites or relies on it; no file here names an earlier analysis, its folder or its directive ids (`tests/test_architecture.py` enforces this).
