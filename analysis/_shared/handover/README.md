# Published Cross-Domain Hand-Overs (`analysis/_shared/handover/`)

Each engineering domain publishes the cross-domain quantities other domains depend on in a single
owner file: `analysis/_shared/handover/<owner>.yaml` (PLAN.md Rule 2 & Appendix A).

- **One file per owner:** Only `<owner>` writes `<owner>.yaml`; parallel agents never touch the same
  hand-over file.
- **Placeholders + convergence (Rule 3):** Until an owner publishes its real breadth values, its
  hand-over file carries frozen values tagged `placeholder: true`. Every downstream row computed from
  a placeholder propagates that tag until the Step 4 convergence pass (`brd-11`).
- **Contract schema & validator:** Implemented in `tools/handover.py` in Step 2.

Planned owner files (Appendix A):
- `power.yaml`
- `thermal.yaml`
- `rf_chain.yaml`
- `if_adc.yaml`
- `supply_noise.yaml`
- `layout.yaml`
