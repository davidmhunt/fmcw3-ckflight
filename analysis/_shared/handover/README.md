# Published Cross-Domain Hand-Overs (`analysis/_shared/handover/`)

Each engineering domain publishes the cross-domain quantities other domains depend on in a single
owner file: `analysis/_shared/handover/<owner>.yaml` (PLAN.md Rule 2 & Appendix A).

- **One file per owner:** Only `<owner>` writes `<owner>.yaml`; parallel agents never touch the same
  hand-over file.
- **Placeholders + convergence (Rule 3):** Until an owner publishes its real breadth values, its
  hand-over file carries frozen values tagged `placeholder: true`. Every downstream row computed from
  a placeholder propagates that tag until the Step 4 convergence pass (`brd-11`).
- **Contract schema & validator:** Implemented in `tools/handover.py` (Rules 2, 3, 5).
- **Strict domain-level DAG (Rule 5 Option A):** `power/` does not consume `thermal.yaml`; both
  domain-level and quantity-level cycles are rejected by `tools/handover.py`.

Publishing physics domains (10 owner files, Appendix A):
- `power.yaml`
- `thermal.yaml`
- `sequencing.yaml`
- `rf_chain.yaml`
- `if_adc.yaml`
- `supply_noise.yaml`
- `layout.yaml`
- `clocks.yaml`
- `digital_io.yaml`
- `spurs.yaml`

Non-publishing consumer domains:
- `bringup` (`brd-12`) — consumes `power`, `sequencing`, `clocks`, `digital_io`; generates `docs/bringup-procedure.md`.
- `system` (`brd-11`) — consumes all 10 published hand-overs, `analysis/index.yaml`, and `spec/`.
